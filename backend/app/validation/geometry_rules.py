"""Road geometry consistency validation rules."""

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


class RoadGeometryConsistencyRule(ValidationRule):
    """Compare semantically equivalent road geometry parameters across compatible units."""

    rule_id = "VAL-GEO-001"
    rule_name = "Road Geometry Parameter Consistency"
    description = "Normalizes compatible geometry units and verifies consistency per geometry field."
    category = "geometry"
    domain = "road_geometry"
    rule_kind = "CONSISTENCY"
    applicable_entity_types = ("road_geometry",)
    required_fields = (
        "road_length",
        "carriageway_width",
        "lane_width",
        "shoulder_width",
        "median_width",
        "formation_width",
        "right_of_way",
        "number_of_lanes",
    )
    tolerance = "1e-6 canonical unit"

    def evaluate(
        self,
        entities: list[ExtractedEntityRecord],
        context: ValidationContext,
    ) -> list[ValidationFindingCandidate]:
        geo_entities = [e for e in entities if e.entity_type == "road_geometry"]
        if not geo_entities:
            return [
                make_not_evaluated(
                    self,
                    "No road_geometry entities were extracted from the document.",
                )
            ]

        by_field: dict[str, list[ExtractedEntityRecord]] = defaultdict(list)
        for ent in geo_entities:
            by_field[ent.field_name].append(ent)

        findings: list[ValidationFindingCandidate] = []
        for field_name, group in sorted(by_field.items()):
            refs = [build_source_reference(e) for e in group]
            ids = [e.id for e in group]

            converted: list[tuple[ExtractedEntityRecord, float, str]] = []
            ambiguous: list[ExtractedEntityRecord] = []

            for ent in group:
                if ent.extraction_status == "ambiguous":
                    ambiguous.append(ent)
                    continue
                conv = convert_to_canonical_unit(ent.normalized_value, ent.normalized_unit)
                if conv is None:
                    ambiguous.append(ent)
                else:
                    converted.append((ent, conv[0], conv[1]))

            if ambiguous:
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="REVIEW_REQUIRED",
                        summary=f"Ambiguous or incompatible unit for geometry field '{field_name}'.",
                        explanation="At least one occurrence lacks a convertible unit and cannot be compared reliably.",
                        observed_value=", ".join(e.raw_value for e in group),
                        tolerance=self.tolerance,
                        source_entity_ids=ids,
                        source_references=refs,
                        rule_version=self.rule_version,
                    )
                )
                continue

            units_seen = {u for _, _, u in converted}
            if len(units_seen) > 1:
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="REVIEW_REQUIRED",
                        summary=f"Incompatible canonical units for '{field_name}': {sorted(units_seen)}.",
                        explanation="Values use incompatible physical unit dimensions.",
                        observed_value=", ".join(e.raw_value for e in group),
                        tolerance=self.tolerance,
                        source_entity_ids=ids,
                        source_references=refs,
                        rule_version=self.rule_version,
                    )
                )
                continue

            unit = next(iter(units_seen))
            vals = [v for _, v, _ in converted]
            spread = max(vals) - min(vals)

            if spread <= 1e-6:
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="PASS",
                        summary=f"Geometry '{field_name}' is consistent at {vals[0]:g} {unit}.",
                        explanation=f"Evaluated {len(converted)} occurrence(s) of '{field_name}' with compatible units.",
                        expected_value=f"{vals[0]:g} {unit}",
                        observed_value=f"{vals[0]:g} {unit}",
                        difference=f"0 {unit}",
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
                        summary=f"Conflicting values for '{field_name}': {min(vals):g} {unit} vs {max(vals):g} {unit}.",
                        explanation="Equivalent road geometry parameter differs across extracted sources.",
                        expected_value=f"{min(vals):g} {unit}",
                        observed_value=f"{max(vals):g} {unit}",
                        difference=f"{spread:g} {unit}",
                        tolerance=self.tolerance,
                        source_entity_ids=ids,
                        source_references=refs,
                        rule_version=self.rule_version,
                    )
                )

        return findings
