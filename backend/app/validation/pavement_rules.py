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


class PavementTotalThicknessArithmeticRule(ValidationRule):
    """Verify sum of individual pavement layer thicknesses against reported total pavement thickness."""

    rule_id = "VAL-PAV-002"
    rule_name = "Pavement Total Thickness Arithmetic Consistency"
    description = (
        "Sums distinct pavement layers (e.g. BC, DBM, WMM, GSB) in mm and compares "
        "against extracted total pavement/crust thickness when both are present."
    )
    category = "pavement"
    domain = "pavement_engineering"
    rule_kind = "ARITHMETIC"
    applicable_entity_types = ("pavement_design",)
    required_fields = ("pavement_layer",)
    tolerance = "1 mm"

    TOTAL_LAYER_NAMES = {"TOTAL", "TOTAL_THICKNESS", "TOTAL_CRUST", "CRUST_THICKNESS"}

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
                    "No pavement_design entities were extracted.",
                )
            ]

        totals: list[ExtractedEntityRecord] = []
        layers_by_name: dict[str, list[ExtractedEntityRecord]] = defaultdict(list)
        for ent in pav_entities:
            layer_name = str((ent.attributes or {}).get("layer_name") or ent.field_name).strip().upper()
            if layer_name in self.TOTAL_LAYER_NAMES:
                totals.append(ent)
            else:
                layers_by_name[layer_name].append(ent)

        if not totals or len(layers_by_name) < 2:
            return [
                make_not_evaluated(
                    self,
                    "Requires an explicit total pavement/crust thickness and at least two individual layers.",
                    entities=pav_entities,
                )
            ]

        involved = totals + [e for grp in layers_by_name.values() for e in grp]
        refs = [build_source_reference(e) for e in involved]
        ids = [e.id for e in involved]

        layer_sum_mm = 0.0
        for layer_name, grp in sorted(layers_by_name.items()):
            vals_mm: list[float] = []
            for ent in grp:
                conv = convert_to_canonical_unit(ent.normalized_value, ent.normalized_unit)
                if conv is None or conv[1] != "metres" or conv[0] <= 0:
                    return [
                        ValidationFindingCandidate(
                            rule_id=self.rule_id,
                            rule_name=self.rule_name,
                            validation_category=self.category,
                            validation_status="REVIEW_REQUIRED",
                            summary=f"Layer '{layer_name}' lacks valid positive thickness.",
                            explanation="Cannot compute total pavement crust sum without positive mm/m thickness.",
                            tolerance=self.tolerance,
                            source_entity_ids=ids,
                            source_references=refs,
                            rule_version=self.rule_version,
                        )
                    ]
                vals_mm.append(round(conv[0] * 1000.0, 2))
            if len(set(vals_mm)) > 1:
                return [
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="REVIEW_REQUIRED",
                        summary=f"Conflicting thicknesses for layer '{layer_name}' prevent total crust summation.",
                        explanation="Resolve conflicting individual layer thicknesses before comparing total crust thickness.",
                        tolerance=self.tolerance,
                        source_entity_ids=ids,
                        source_references=refs,
                        rule_version=self.rule_version,
                    )
                ]
            layer_sum_mm += vals_mm[0]

        tot_vals_mm: list[float] = []
        for tot in totals:
            conv = convert_to_canonical_unit(tot.normalized_value, tot.normalized_unit)
            if conv is None or conv[1] != "metres" or conv[0] <= 0:
                return [
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="REVIEW_REQUIRED",
                        summary="Reported total pavement thickness lacks valid positive length.",
                        explanation="Cannot compare total pavement thickness without positive unit normalization.",
                        tolerance=self.tolerance,
                        source_entity_ids=ids,
                        source_references=refs,
                        rule_version=self.rule_version,
                    )
                ]
            tot_vals_mm.append(round(conv[0] * 1000.0, 2))

        if len(set(tot_vals_mm)) > 1:
            return [
                ValidationFindingCandidate(
                    rule_id=self.rule_id,
                    rule_name=self.rule_name,
                    validation_category=self.category,
                    validation_status="REVIEW_REQUIRED",
                    summary="Multiple conflicting total pavement thickness values reported.",
                    explanation="Reported total crust thickness is inconsistent across extracted sources.",
                    tolerance=self.tolerance,
                    source_entity_ids=ids,
                    source_references=refs,
                    rule_version=self.rule_version,
                )
            ]

        reported_total_mm = tot_vals_mm[0]
        diff_mm = round(abs(layer_sum_mm - reported_total_mm), 2)
        if diff_mm <= 1.0:
            return [
                ValidationFindingCandidate(
                    rule_id=self.rule_id,
                    rule_name=self.rule_name,
                    validation_category=self.category,
                    validation_status="PASS",
                    summary=f"Sum of {len(layers_by_name)} pavement layers ({layer_sum_mm:g} mm) matches reported total ({reported_total_mm:g} mm).",
                    explanation="Individual pavement layer thicknesses sum to the reported total crust thickness.",
                    expected_value=f"{layer_sum_mm:g} mm",
                    observed_value=f"{reported_total_mm:g} mm",
                    difference=f"{diff_mm:g} mm",
                    tolerance=self.tolerance,
                    source_entity_ids=ids,
                    source_references=refs,
                    rule_version=self.rule_version,
                )
            ]

        return [
            ValidationFindingCandidate(
                rule_id=self.rule_id,
                rule_name=self.rule_name,
                validation_category=self.category,
                validation_status="FAIL",
                summary=f"Sum of pavement layers ({layer_sum_mm:g} mm) differs from reported total ({reported_total_mm:g} mm).",
                explanation="Sum of individual pavement layers does not equal the reported total crust thickness.",
                expected_value=f"{layer_sum_mm:g} mm",
                observed_value=f"{reported_total_mm:g} mm",
                difference=f"{diff_mm:g} mm",
                tolerance=self.tolerance,
                source_entity_ids=ids,
                source_references=refs,
                rule_version=self.rule_version,
            )
        ]
