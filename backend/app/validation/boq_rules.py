"""BOQ completeness, unit consistency, duplicate reference, and arithmetic rules."""

from collections import defaultdict
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from app.models.extracted_entity import ExtractedEntityRecord
from app.validation.base import (
    ValidationContext,
    ValidationFindingCandidate,
    ValidationRule,
    build_source_reference,
    make_not_evaluated,
)


def _to_decimal(raw: str | None) -> Decimal | None:
    if not raw:
        return None
    cleaned = str(raw).replace(",", "").strip()
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


class BOQConsistencyRule(ValidationRule):
    """Validate BOQ item completeness, duplicate item numbers, and unit consistency."""

    rule_id = "VAL-BOQ-001"
    rule_name = "BOQ Completeness, Units & Duplicate Reference Check"
    description = "Checks BOQ items for missing identifiers/units/quantities, duplicate item numbers, and unit mismatches."
    category = "boq"
    domain = "cost_boq_compliance"
    rule_kind = "COMPLETENESS"
    applicable_entity_types = ("boq_schedule",)
    required_fields = ("boq_item",)

    def evaluate(
        self,
        entities: list[ExtractedEntityRecord],
        context: ValidationContext,
    ) -> list[ValidationFindingCandidate]:
        boq_items = [e for e in entities if e.entity_type == "boq_schedule"]
        if not boq_items:
            return [
                make_not_evaluated(
                    self,
                    "No boq_schedule entities were extracted from the document.",
                )
            ]

        findings: list[ValidationFindingCandidate] = []
        by_item_no: dict[str, list[ExtractedEntityRecord]] = defaultdict(list)

        for ent in boq_items:
            attrs = ent.attributes or {}
            item_no = (attrs.get("item_number") or "").strip()
            unit = (attrs.get("unit") or "").strip()
            qty = attrs.get("quantity")
            rate = attrs.get("rate")

            missing: list[str] = []
            if not item_no:
                missing.append("item_number")
            if not unit:
                missing.append("unit")
            if not qty:
                missing.append("quantity")
            if not rate:
                missing.append("rate")

            if missing:
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="REVIEW_REQUIRED",
                        summary=f"BOQ item '{ent.raw_value[:60]}' is missing {', '.join(missing)}.",
                        explanation="Required BOQ fields are incomplete for full verification.",
                        observed_value=f"missing: {', '.join(missing)}",
                        source_entity_ids=[ent.id],
                        source_references=[build_source_reference(ent)],
                        rule_version=self.rule_version,
                    )
                )

            if item_no:
                by_item_no[item_no.upper()].append(ent)

        for item_no, group in sorted(by_item_no.items()):
            if len(group) < 2:
                continue
            units = {(e.attributes or {}).get("unit", "").strip().lower() for e in group if (e.attributes or {}).get("unit")}
            refs = [build_source_reference(e) for e in group]
            ids = [e.id for e in group]
            if len(units) > 1:
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="FAIL",
                        summary=f"BOQ item '{item_no}' has inconsistent units: {sorted(units)}.",
                        explanation="Duplicate/repeated BOQ item number uses conflicting measurement units.",
                        observed_value=", ".join(sorted(units)),
                        source_entity_ids=ids,
                        source_references=refs,
                        rule_version=self.rule_version,
                    )
                )
            else:
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="REVIEW_REQUIRED",
                        summary=f"Duplicate BOQ item number '{item_no}' appears {len(group)} times.",
                        explanation="Repeated BOQ item identifier requires review to confirm whether it is a duplicate or separate schedule.",
                        observed_value=f"{len(group)} occurrences",
                        source_entity_ids=ids,
                        source_references=refs,
                        rule_version=self.rule_version,
                    )
                )

        if not findings:
            findings.append(
                ValidationFindingCandidate(
                    rule_id=self.rule_id,
                    rule_name=self.rule_name,
                    validation_category=self.category,
                    validation_status="PASS",
                    summary=f"All {len(boq_items)} BOQ item(s) have identifiers, units, quantities, and rates.",
                    explanation="No missing required BOQ fields or duplicate item numbers detected.",
                    source_entity_ids=[e.id for e in boq_items],
                    source_references=[build_source_reference(e) for e in boq_items],
                    rule_version=self.rule_version,
                )
            )

        return findings


class BOQArithmeticRule(ValidationRule):
    """Verify quantity * rate == amount when all three numeric inputs are explicitly present."""

    rule_id = "VAL-BOQ-002"
    rule_name = "BOQ Quantity x Rate Arithmetic Check"
    description = "Recalculates quantity * rate (ROUND_HALF_UP to 2 decimals) and compares with reported amount."
    category = "boq"
    domain = "cost_boq_compliance"
    rule_kind = "ARITHMETIC"
    applicable_entity_types = ("boq_schedule",)
    required_fields = ("boq_item",)
    tolerance = "0.01 (ROUND_HALF_UP 2 decimals)"

    def evaluate(
        self,
        entities: list[ExtractedEntityRecord],
        context: ValidationContext,
    ) -> list[ValidationFindingCandidate]:
        boq_items = [e for e in entities if e.entity_type == "boq_schedule"]
        if not boq_items:
            return [
                make_not_evaluated(
                    self,
                    "No boq_schedule entities were extracted from the document.",
                )
            ]

        findings: list[ValidationFindingCandidate] = []
        for ent in boq_items:
            attrs = ent.attributes or {}
            qty_raw = attrs.get("quantity")
            rate_raw = attrs.get("rate")
            amt_raw = attrs.get("amount")

            qty = _to_decimal(qty_raw)
            rate = _to_decimal(rate_raw)
            amt = _to_decimal(amt_raw)

            if qty is None or rate is None or amt is None:
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="REVIEW_REQUIRED",
                        summary=f"BOQ arithmetic skipped for '{ent.raw_value[:50]}': incomplete numeric inputs.",
                        explanation="Quantity, rate, and amount must all be numeric to verify arithmetic.",
                        observed_value=f"qty={qty_raw}, rate={rate_raw}, amount={amt_raw}",
                        tolerance=self.tolerance,
                        source_entity_ids=[ent.id],
                        source_references=[build_source_reference(ent)],
                        rule_version=self.rule_version,
                    )
                )
                continue

            calculated = (qty * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            diff = abs(calculated - amt)
            tol = Decimal(str(context.amount_tolerance_inr))

            if diff <= tol:
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="PASS",
                        summary=f"BOQ arithmetic verified for '{ent.raw_value[:50]}'.",
                        explanation=f"{qty_raw} * {rate_raw} = {calculated} matches reported {amt_raw}.",
                        expected_value=str(calculated),
                        observed_value=str(amt),
                        difference=str(diff),
                        tolerance=self.tolerance,
                        source_entity_ids=[ent.id],
                        source_references=[build_source_reference(ent)],
                        rule_version=self.rule_version,
                        attributes={"rounding": "ROUND_HALF_UP_2DP", "calculated_amount": str(calculated)},
                    )
                )
            else:
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="FAIL",
                        summary=f"BOQ arithmetic mismatch for '{ent.raw_value[:50]}'.",
                        explanation=f"Calculated {qty_raw} * {rate_raw} = {calculated}, but reported amount is {amt_raw}.",
                        expected_value=str(calculated),
                        observed_value=str(amt),
                        difference=str(diff),
                        tolerance=self.tolerance,
                        source_entity_ids=[ent.id],
                        source_references=[build_source_reference(ent)],
                        rule_version=self.rule_version,
                        attributes={"rounding": "ROUND_HALF_UP_2DP", "calculated_amount": str(calculated)},
                    )
                )

        return findings
