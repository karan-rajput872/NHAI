"""Cost estimate consistency and component-sum validation rules."""

from collections import defaultdict
from decimal import Decimal, InvalidOperation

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

        # 1. Check repeated component amounts of the same field_name
        by_field: dict[str, list[ExtractedEntityRecord]] = defaultdict(list)
        for c in components:
            by_field[c.field_name].append(c)

        for field_name, group in sorted(by_field.items()):
            if len(group) < 2:
                continue
            units = {e.normalized_unit for e in group}
            vals = [_to_dec(e.normalized_value) for e in group]
            refs = [build_source_reference(e) for e in group]
            ids = [e.id for e in group]
            if len(units) > 1 or any(v is None for v in vals):
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="REVIEW_REQUIRED",
                        summary=f"Cost component '{field_name}' uses mixed or ambiguous units.",
                        explanation="Repeated component cost entries cannot be compared directly due to unit differences.",
                        observed_value=", ".join(e.raw_value for e in group),
                        tolerance=self.tolerance,
                        source_entity_ids=ids,
                        source_references=refs,
                        rule_version=self.rule_version,
                    )
                )
            elif len(set(vals)) > 1:
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="FAIL",
                        summary=f"Conflicting repeated cost for '{field_name}'.",
                        explanation="Same cost component reports different values across document sources.",
                        expected_value=str(min(vals)),  # type: ignore[arg-type]
                        observed_value=str(max(vals)),  # type: ignore[arg-type]
                        difference=str(max(vals) - min(vals)),  # type: ignore[operator]
                        tolerance=self.tolerance,
                        source_entity_ids=ids,
                        source_references=refs,
                        rule_version=self.rule_version,
                    )
                )

        # 2. Compare component sum vs grand_total when both exist in the same currency unit
        if totals and components:
            for tot in totals:
                tot_val = _to_dec(tot.normalized_value)
                tot_unit = tot.normalized_unit
                if tot_val is None or not tot_unit:
                    findings.append(
                        ValidationFindingCandidate(
                            rule_id=self.rule_id,
                            rule_name=self.rule_name,
                            validation_category=self.category,
                            validation_status="REVIEW_REQUIRED",
                            summary="Grand total lacks clear numeric value or currency scale.",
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
                same_unit = [c for c in scoped if c.normalized_unit == tot_unit and _to_dec(c.normalized_value) is not None]
                if not same_unit:
                    findings.append(
                        ValidationFindingCandidate(
                            rule_id=self.rule_id,
                            rule_name=self.rule_name,
                            validation_category=self.category,
                            validation_status="REVIEW_REQUIRED",
                            summary="Cannot reconcile grand total with component costs due to missing or differing currency scale.",
                            explanation=f"Grand total is in {tot_unit}, but no matching-scale component costs were found in scope.",
                            observed_value=tot.raw_value,
                            tolerance=self.tolerance,
                            source_entity_ids=[tot.id] + [c.id for c in scoped],
                            source_references=[build_source_reference(tot)] + [build_source_reference(c) for c in scoped],
                            rule_version=self.rule_version,
                        )
                    )
                    continue

                comp_sum = sum(_to_dec(c.normalized_value) for c in same_unit)  # type: ignore[misc]
                diff = abs(comp_sum - tot_val)
                refs = [build_source_reference(tot)] + [build_source_reference(c) for c in same_unit]
                ids = [tot.id] + [c.id for c in same_unit]

                if diff <= Decimal("0.01"):
                    findings.append(
                        ValidationFindingCandidate(
                            rule_id=self.rule_id,
                            rule_name=self.rule_name,
                            validation_category=self.category,
                            validation_status="PASS",
                            summary=f"Cost components sum ({comp_sum} {tot_unit}) matches grand total ({tot_val} {tot_unit}).",
                            explanation=f"Summed {len(same_unit)} component cost(s) in {tot_unit}.",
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
