"""Cost estimate consistency and component-sum validation rules."""

from collections import defaultdict
from decimal import Decimal, InvalidOperation

from app.extraction.normalizers import convert_cost_unit, normalize_cost_to_lakh
from app.models.extracted_entity import ExtractedEntityRecord
from app.validation.base import (
    ValidationContext,
    ValidationFindingCandidate,
    ValidationRule,
    build_source_reference,
    make_not_evaluated,
)


def _to_dec(val: str | None) -> Decimal | None:
    if not val:
        return None
    try:
        return Decimal(str(val).replace(",", "").strip())
    except InvalidOperation:
        return None


class CostEstimateConsistencyRule(ValidationRule):
    """Compare repeated component costs and verify component sum against grand total when units match."""

    rule_id = "VAL-COST-001"
    rule_name = "Cost Estimate Component & Total Consistency"
    description = "Checks repeated component amounts and recalculates sum of components against grand total."
    category = "cost"
    domain = "cost_boq_compliance"
    rule_kind = "CONSISTENCY"
    applicable_entity_types = ("cost_estimate",)
    required_fields = ("component_cost", "grand_total")
    tolerance = "0.01 in reported unit"

    def evaluate(
        self,
        entities: list[ExtractedEntityRecord],
        context: ValidationContext,
    ) -> list[ValidationFindingCandidate]:
        costs = [e for e in entities if e.entity_type == "cost_estimate"]
        if not costs:
            return [
                make_not_evaluated(
                    self,
                    "No cost_estimate entities were extracted from the document.",
                )
            ]

        findings: list[ValidationFindingCandidate] = []
        components = [e for e in costs if e.entity_subtype == "component_cost"]
        totals = [e for e in costs if e.entity_subtype == "grand_total"]

        # 1. Check repeated component amounts of the same field_name (with lakh/crore normalization)
        by_field: dict[str, list[ExtractedEntityRecord]] = defaultdict(list)
        for c in components:
            by_field[c.field_name].append(c)

        for field_name, group in sorted(by_field.items()):
            if len(group) < 2:
                continue
            vals_lakh = [normalize_cost_to_lakh(e.normalized_value, e.normalized_unit) for e in group]
            refs = [build_source_reference(e) for e in group]
            ids = [e.id for e in group]
            if any(v is None for v in vals_lakh):
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="REVIEW_REQUIRED",
                        summary=f"Cost component '{field_name}' uses unsupported or missing units.",
                        explanation="Repeated component cost entries cannot be converted to a common INR scale reliably.",
                        observed_value=", ".join(e.raw_value for e in group),
                        tolerance=self.tolerance,
                        source_entity_ids=ids,
                        source_references=refs,
                        rule_version=self.rule_version,
                    )
                )
            else:
                non_null = [v for v in vals_lakh if v is not None]
                spread = max(non_null) - min(non_null)
                if spread > Decimal("0.01"):
                    findings.append(
                        ValidationFindingCandidate(
                            rule_id=self.rule_id,
                            rule_name=self.rule_name,
                            validation_category=self.category,
                            validation_status="FAIL",
                            summary=f"Conflicting repeated cost for '{field_name}'.",
                            explanation="Same cost component reports different values across document sources after INR_lakh normalization.",
                            expected_value=f"{min(non_null)} INR_lakh",
                            observed_value=f"{max(non_null)} INR_lakh",
                            difference=f"{spread} INR_lakh",
                            tolerance="0.01 INR_lakh",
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
                            validation_status="PASS",
                            summary=f"Cost component '{field_name}' is consistent across {len(group)} sources ({non_null[0]} INR_lakh).",
                            explanation="Repeated component costs are equivalent after INR lakh/crore normalization.",
                            expected_value=f"{non_null[0]} INR_lakh",
                            observed_value=f"{non_null[0]} INR_lakh",
                            difference="0 INR_lakh",
                            tolerance="0.01 INR_lakh",
                            source_entity_ids=ids,
                            source_references=refs,
                            rule_version=self.rule_version,
                        )
                    )

        # 2. Compare component sum vs grand_total across compatible INR scales
        if totals and components:
            for tot in totals:
                tot_val = _to_dec(tot.normalized_value)
                tot_unit = tot.normalized_unit
                if tot_val is None or not tot_unit or normalize_cost_to_lakh(tot.normalized_value, tot_unit) is None:
                    findings.append(
                        ValidationFindingCandidate(
                            rule_id=self.rule_id,
                            rule_name=self.rule_name,
                            validation_category=self.category,
                            validation_status="REVIEW_REQUIRED",
                            summary="Grand total lacks clear numeric value or supported currency scale.",
                            explanation="Cannot verify cost summation without normalized grand total.",
                            observed_value=tot.raw_value,
                            tolerance=self.tolerance,
                            source_entity_ids=[tot.id],
                            source_references=[build_source_reference(tot)],
                            rule_version=self.rule_version,
                        )
                    )
                    continue

                # Prefer components from the same source_table_id if total came from a table
                scoped = (
                    [c for c in components if c.source_table_id == tot.source_table_id]
                    if tot.source_table_id
                    else components
                )
                converted_pairs: list[tuple[ExtractedEntityRecord, Decimal]] = []
                unconvertible = False
                for c in scoped:
                    conv_val = convert_cost_unit(c.normalized_value, c.normalized_unit, tot_unit)
                    if conv_val is None:
                        unconvertible = True
                    else:
                        converted_pairs.append((c, conv_val))

                if not converted_pairs or unconvertible:
                    findings.append(
                        ValidationFindingCandidate(
                            rule_id=self.rule_id,
                            rule_name=self.rule_name,
                            validation_category=self.category,
                            validation_status="REVIEW_REQUIRED",
                            summary="Cannot reconcile grand total with component costs due to missing or unsupported currency scale.",
                            explanation=f"Grand total is in {tot_unit}, and one or more component costs could not be converted.",
                            observed_value=tot.raw_value,
                            tolerance=self.tolerance,
                            source_entity_ids=[tot.id] + [c.id for c in scoped],
                            source_references=[build_source_reference(tot)] + [build_source_reference(c) for c in scoped],
                            rule_version=self.rule_version,
                        )
                    )
                    continue

                comp_sum = sum(val for _, val in converted_pairs)
                diff = abs(comp_sum - tot_val)
                refs = [build_source_reference(tot)] + [build_source_reference(c) for c, _ in converted_pairs]
                ids = [tot.id] + [c.id for c, _ in converted_pairs]

                if diff <= Decimal("0.01"):
                    findings.append(
                        ValidationFindingCandidate(
                            rule_id=self.rule_id,
                            rule_name=self.rule_name,
                            validation_category=self.category,
                            validation_status="PASS",
                            summary=f"Cost components sum ({comp_sum} {tot_unit}) matches grand total ({tot_val} {tot_unit}).",
                            explanation=f"Summed {len(converted_pairs)} component cost(s) normalized to {tot_unit}.",
                            expected_value=f"{comp_sum} {tot_unit}",
                            observed_value=f"{tot_val} {tot_unit}",
                            difference=f"{diff} {tot_unit}",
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
                            validation_status="FAIL",
                            summary=f"Cost sum ({comp_sum} {tot_unit}) differs from grand total ({tot_val} {tot_unit}).",
                            explanation="Sum of extracted cost components does not equal the reported grand total.",
                            expected_value=f"{comp_sum} {tot_unit}",
                            observed_value=f"{tot_val} {tot_unit}",
                            difference=f"{diff} {tot_unit}",
                            tolerance=self.tolerance,
                            source_entity_ids=ids,
                            source_references=refs,
                            rule_version=self.rule_version,
                        )
                    )
        elif not findings:
            return [
                make_not_evaluated(
                    self,
                    "Insufficient cost components or grand total to perform summation check.",
                    entities=costs,
                )
            ]

        return findings


class BOQCostEstimateReconciliationRule(ValidationRule):
    """Compare sum of BOQ item amounts against extracted cost estimate grand total."""

    rule_id = "VAL-COST-002"
    rule_name = "BOQ Sum vs Cost Estimate Total Consistency"
    description = (
        "Sums normalized BOQ item amounts and compares against cost_estimate grand_total "
        "without inventing arbitrary cost deviation percentages."
    )
    category = "cost"
    domain = "cost_boq_compliance"
    rule_kind = "CONSISTENCY"
    applicable_entity_types = ("boq_schedule", "cost_estimate")
    required_fields = ("boq_item", "grand_total")
    tolerance = "0.01 INR_lakh"

    def evaluate(
        self,
        entities: list[ExtractedEntityRecord],
        context: ValidationContext,
    ) -> list[ValidationFindingCandidate]:
        boq_items = [e for e in entities if e.entity_type == "boq_schedule"]
        totals = [
            e
            for e in entities
            if e.entity_type == "cost_estimate"
            and (e.entity_subtype == "grand_total" or e.field_name == "total_cost")
        ]

        if not boq_items or not totals:
            return [
                make_not_evaluated(
                    self,
                    "Requires both boq_schedule items and a cost_estimate grand_total.",
                    entities=boq_items + totals,
                )
            ]

        involved = boq_items + totals
        refs = [build_source_reference(e) for e in involved]
        ids = [e.id for e in involved]

        boq_sum_lakh = Decimal("0")
        for ent in boq_items:
            attrs = ent.attributes or {}
            amt_raw = attrs.get("amount") or ent.normalized_value
            unit = attrs.get("currency_unit") or ent.normalized_unit or "inr"
            lakh_val = normalize_cost_to_lakh(str(amt_raw) if amt_raw is not None else None, str(unit))
            if lakh_val is None or lakh_val < 0:
                return [
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="REVIEW_REQUIRED",
                        summary="One or more BOQ items lack a valid non-negative normalizable amount.",
                        explanation="Cannot compare BOQ sum against cost estimate total when BOQ item amounts are missing, negative, or unconvertible.",
                        tolerance=self.tolerance,
                        source_entity_ids=ids,
                        source_references=refs,
                        rule_version=self.rule_version,
                    )
                ]
            boq_sum_lakh += Decimal(str(lakh_val))

        findings: list[ValidationFindingCandidate] = []
        tol = Decimal("0.01")
        for tot in totals:
            tot_lakh_raw = normalize_cost_to_lakh(tot.normalized_value, tot.normalized_unit)
            if tot_lakh_raw is None or tot_lakh_raw < 0:
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="REVIEW_REQUIRED",
                        summary="Cost estimate grand total lacks a valid non-negative normalizable currency scale.",
                        explanation="Cannot reconcile BOQ sum against grand total without non-negative INR scale normalization.",
                        observed_value=tot.raw_value,
                        tolerance=self.tolerance,
                        source_entity_ids=[tot.id],
                        source_references=[build_source_reference(tot)],
                        rule_version=self.rule_version,
                    )
                )
                continue

            tot_lakh = Decimal(str(tot_lakh_raw)).quantize(Decimal("0.01"))
            boq_q = boq_sum_lakh.quantize(Decimal("0.01"))
            diff = abs(boq_q - tot_lakh)
            if diff <= tol:
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="PASS",
                        summary=f"BOQ sum ({boq_q} INR_lakh) matches cost estimate grand total ({tot_lakh} INR_lakh).",
                        explanation="Sum of BOQ item amounts equals the reported cost estimate grand total within tolerance.",
                        expected_value=f"{boq_q} INR_lakh",
                        observed_value=f"{tot_lakh} INR_lakh",
                        difference=f"{diff} INR_lakh",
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
                        validation_status="FAIL",
                        summary=f"BOQ sum ({boq_q} INR_lakh) differs from cost estimate total ({tot_lakh} INR_lakh).",
                        explanation="Sum of BOQ item amounts does not equal the reported cost estimate grand total.",
                        expected_value=f"{boq_q} INR_lakh",
                        observed_value=f"{tot_lakh} INR_lakh",
                        difference=f"{diff} INR_lakh",
                        tolerance=self.tolerance,
                        source_entity_ids=ids,
                        source_references=refs,
                        rule_version=self.rule_version,
                    )
                )

        return findings
