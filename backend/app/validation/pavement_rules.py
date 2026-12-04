"""Pavement design consistency validation rules."""

from collections import defaultdict

from app.models.extracted_entity import ExtractedEntityRecord
from app.validation.base import (
    ValidationContext,
    ValidationFindingCandidate,
    ValidationRule,
    build_source_reference,
    make_not_evaluated,
)
from app.validation.comparison import convert_to_canonical_unit


class PavementThicknessConsistencyRule(ValidationRule):
    """Compare pavement layer thicknesses across design text and technical schedules."""

    rule_id = "VAL-PAV-001"
    rule_name = "Pavement Layer Thickness Consistency"
    description = "Compares layer thickness per pavement layer across extracted sources without assuming which is correct."
    category = "pavement"
    domain = "pavement_engineering"
    rule_kind = "CONSISTENCY"
    applicable_entity_types = ("pavement_design",)
    required_fields = ("pavement_layer",)
    tolerance = "0 mm (exact)"

    def evaluate(
        self,
        entities: list[ExtractedEntityRecord],
        context: ValidationContext,
    ) -> list[ValidationFindingCandidate]:
        pav_entities = [e for e in entities if e.entity_type == "pavement_design"]
        if not pav_entities:
            return [
                make_not_evaluated(
                    self,
                    "No pavement_design entities were extracted from the document.",
                )
            ]

        by_layer: dict[str, list[ExtractedEntityRecord]] = defaultdict(list)
        for ent in pav_entities:
            layer = str((ent.attributes or {}).get("layer_name") or ent.field_name).upper()
            by_layer[layer].append(ent)

        findings: list[ValidationFindingCandidate] = []
        for layer, group in sorted(by_layer.items()):
            refs = [build_source_reference(e) for e in group]
            ids = [e.id for e in group]

            ambiguous = [e for e in group if e.extraction_status == "ambiguous" or not e.normalized_value]
            if ambiguous:
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="REVIEW_REQUIRED",
                        summary=f"Pavement layer {layer} has ambiguous thickness/unit.",
                        explanation="One or more extracted pavement layer values lack an explicit thickness unit.",
                        observed_value=", ".join(e.raw_value for e in group),
                        tolerance=self.tolerance,
                        source_entity_ids=ids,
                        source_references=refs,
                        rule_version=self.rule_version,
                    )
                )
                continue

            converted_mm: list[float] = []
            for ent in group:
                conv = convert_to_canonical_unit(ent.normalized_value, ent.normalized_unit)
                if conv is None or conv[1] != "metres":
                    converted_mm = []
                    break
                converted_mm.append(round(conv[0] * 1000.0, 4))

            if not converted_mm:
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="REVIEW_REQUIRED",
                        summary=f"Pavement layer {layer} uses non-comparable units.",
                        explanation="Could not normalize all layer thicknesses to millimetres.",
                        observed_value=", ".join(e.raw_value for e in group),
                        tolerance=self.tolerance,
                        source_entity_ids=ids,
                        source_references=refs,
                        rule_version=self.rule_version,
                    )
                )
                continue

            distinct_chainages = {
                (e.attributes or {}).get("chainage")
                for e in group
                if (e.attributes or {}).get("chainage")
            }
            spread = max(converted_mm) - min(converted_mm)

            if spread <= 1e-4:
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="PASS",
                        summary=f"Pavement layer {layer} thickness is consistent at {converted_mm[0]:g} mm.",
                        explanation=f"Evaluated {len(group)} reference(s) for layer {layer}.",
                        expected_value=f"{converted_mm[0]:g} mm",
                        observed_value=f"{converted_mm[0]:g} mm",
                        difference="0 mm",
                        tolerance=self.tolerance,
                        source_entity_ids=ids,
                        source_references=refs,
                        rule_version=self.rule_version,
                    )
                )
            elif len(distinct_chainages) >= 2:
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="REVIEW_REQUIRED",
                        summary=f"Pavement layer {layer} thickness varies across distinct chainage scopes.",
                        explanation="Different thicknesses appear with distinct chainage references; verify whether intentional per section.",
                        observed_value=", ".join(e.raw_value for e in group),
                        difference=f"{spread:g} mm",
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
                        summary=f"Conflicting thickness for layer {layer}: {min(converted_mm):g} mm vs {max(converted_mm):g} mm.",
                        explanation="Same pavement layer reports conflicting thickness values without distinct chainage scope.",
                        expected_value=f"{min(converted_mm):g} mm",
                        observed_value=f"{max(converted_mm):g} mm",
                        difference=f"{spread:g} mm",
                        tolerance=self.tolerance,
                        source_entity_ids=ids,
                        source_references=refs,
                        rule_version=self.rule_version,
                    )
                )

        return findings
