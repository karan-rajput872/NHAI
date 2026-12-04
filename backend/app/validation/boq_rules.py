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


class BOQDuplicateItemConsistencyRule(ValidationRule):
    """Detect duplicate BOQ item numbers with conflicting units or unit rates."""

    rule_id = "VAL-BOQ-003"
    rule_name = "BOQ Duplicate Item & Unit-Rate Consistency"
    description = (
        "Groups BOQ entries by explicit item_number across tables/documents and flags "
        "conflicting units or unit rates."
    )
    category = "boq"
    domain = "cost_boq_compliance"
    rule_kind = "CONSISTENCY"
    applicable_entity_types = ("boq_schedule",)
    required_fields = ("boq_item",)
    tolerance = "Exact unit and rate match per BOQ item_number"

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
                    "No boq_schedule entities were extracted.",
                )
            ]

        by_item_no: dict[str, list[ExtractedEntityRecord]] = defaultdict(list)
        for ent in boq_items:
            attrs = ent.attributes or {}
            item_no = str(attrs.get("item_number") or "").strip().upper()
            if item_no:
                by_item_no[item_no].append(ent)

        multi = {k: v for k, v in by_item_no.items() if len(v) >= 2}
        if not multi:
            return [
                make_not_evaluated(
                    self,
                    "No repeated BOQ item numbers found across schedules/documents.",
                    entities=boq_items,
                )
            ]

        findings: list[ValidationFindingCandidate] = []
        for item_no, grp in sorted(multi.items()):
            refs = [build_source_reference(e) for e in grp]
            ids = [e.id for e in grp]
            units = {
                str((e.attributes or {}).get("item_unit") or e.normalized_unit or "").strip().lower()
                for e in grp
                if (e.attributes or {}).get("item_unit") or e.normalized_unit
            }
            rates = [
                _to_decimal(str((e.attributes or {}).get("rate")))
                for e in grp
                if (e.attributes or {}).get("rate") is not None
            ]

            descriptions = {
                " ".join(
                    str(
                        (e.attributes or {}).get("description")
                        or (e.attributes or {}).get("item_description")
                        or ""
                    )
                    .strip()
                    .lower()
                    .split()
                )
                for e in grp
                if (e.attributes or {}).get("description")
                or (e.attributes or {}).get("item_description")
            }
            if len(descriptions) > 1:
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="REVIEW_REQUIRED",
                        summary=f"BOQ item '{item_no}' appears with differing descriptions across entries.",
                        explanation=(
                            "Repeated BOQ item_number has distinct item descriptions/schedule contexts; "
                            "cannot classify as a unit or rate conflict without confirming item identity."
                        ),
                        observed_value=", ".join(sorted(descriptions)),
                        tolerance=self.tolerance,
                        source_entity_ids=ids,
                        source_references=refs,
                        rule_version=self.rule_version,
                        attributes={"ambiguous_item_descriptions": sorted(descriptions)},
                    )
                )
                continue

            if len(units) > 1:
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="FAIL",
                        summary=f"BOQ item '{item_no}' has conflicting units ({', '.join(sorted(units))}).",
                        explanation="Duplicate BOQ item number specifies incompatible units across entries.",
                        expected_value=sorted(units)[0],
                        observed_value=", ".join(sorted(units)),
                        tolerance=self.tolerance,
                        source_entity_ids=ids,
                        source_references=refs,
                        rule_version=self.rule_version,
                    )
                )
                continue

            valid_rates = [r for r in rates if r is not None]
            if len(valid_rates) >= 2 and len(set(valid_rates)) > 1:
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="FAIL",
                        summary=f"BOQ item '{item_no}' has conflicting unit rates ({min(valid_rates)} vs {max(valid_rates)}).",
                        explanation="Same BOQ item number reports differing unit rates across schedules/documents.",
                        expected_value=str(min(valid_rates)),
                        observed_value=str(max(valid_rates)),
                        difference=str(max(valid_rates) - min(valid_rates)),
                        tolerance=self.tolerance,
                        source_entity_ids=ids,
                        source_references=refs,
                        rule_version=self.rule_version,
                    )
                )
            elif len(valid_rates) >= 2:
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="PASS",
                        summary=f"BOQ item '{item_no}' unit and rate ({valid_rates[0]}) are consistent across {len(grp)} entries.",
                        explanation="Repeated BOQ item number reports identical unit and unit rate.",
                        expected_value=str(valid_rates[0]),
                        observed_value=str(valid_rates[0]),
                        difference="0",
                        tolerance=self.tolerance,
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
                        summary=f"Duplicate BOQ item '{item_no}' lacks complete rate data for comparison.",
                        explanation="Repeated BOQ item number is missing unit rate values in one or more entries.",
                        tolerance=self.tolerance,
                        source_entity_ids=ids,
                        source_references=refs,
                        rule_version=self.rule_version,
                    )
                )

        return findings
