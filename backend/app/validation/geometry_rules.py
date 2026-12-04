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


class CrossSectionWidthCompositionRule(ValidationRule):
    """Verify geometric composition between carriageway_width, lane_width, and number_of_lanes."""

    rule_id = "VAL-GEO-002"
    rule_name = "Cross-Section Width Composition Consistency"
    description = (
        "Checks arithmetic consistency between carriageway_width and "
        "number_of_lanes * lane_width when all three parameters are extracted."
    )
    category = "geometry"
    domain = "road_geometry"
    rule_kind = "CONSISTENCY"
    applicable_entity_types = ("road_geometry",)
    required_fields = ("carriageway_width", "lane_width", "number_of_lanes")
    tolerance = "0.05 m"

    def evaluate(
        self,
        entities: list[ExtractedEntityRecord],
        context: ValidationContext,
    ) -> list[ValidationFindingCandidate]:
        geo = [e for e in entities if e.entity_type == "road_geometry"]
        cws = [e for e in geo if e.field_name == "carriageway_width"]
        lws = [e for e in geo if e.field_name == "lane_width"]
        lanes = [e for e in geo if e.field_name == "number_of_lanes"]

        if not cws or not lws or not lanes:
            return [
                make_not_evaluated(
                    self,
                    "Requires carriageway_width, lane_width, and number_of_lanes to verify cross-section width composition.",
                    entities=cws + lws + lanes,
                )
            ]

        cw_conv = [
            (e, convert_to_canonical_unit(e.normalized_value, e.normalized_unit))
            for e in cws
        ]
        lw_conv = [
            (e, convert_to_canonical_unit(e.normalized_value, e.normalized_unit))
            for e in lws
        ]
        lane_conv = [
            (e, convert_to_canonical_unit(e.normalized_value, e.normalized_unit))
            for e in lanes
        ]

        valid_cw = [(e, c[0]) for e, c in cw_conv if c is not None and c[1] == "metres"]
        valid_lw = [(e, c[0]) for e, c in lw_conv if c is not None and c[1] == "metres"]
        valid_lanes = [(e, c[0]) for e, c in lane_conv if c is not None and c[1] == "lanes"]

        involved = cws + lws + lanes
        refs = [build_source_reference(e) for e in involved]
        ids = [e.id for e in involved]

        if not valid_cw or not valid_lw or not valid_lanes:
            return [
                ValidationFindingCandidate(
                    rule_id=self.rule_id,
                    rule_name=self.rule_name,
                    validation_category=self.category,
                    validation_status="REVIEW_REQUIRED",
                    summary="Cross-section width parameters lack compatible normalized units.",
                    explanation="Cannot verify carriageway_width = number_of_lanes * lane_width without metre and lane normalization.",
                    tolerance=self.tolerance,
                    source_entity_ids=ids,
                    source_references=refs,
                    rule_version=self.rule_version,
                )
            ]

        cw_vals = {round(v, 4) for _, v in valid_cw}
        lw_vals = {round(v, 4) for _, v in valid_lw}
        lane_vals = {round(v, 4) for _, v in valid_lanes}
        if len(cw_vals) > 1 or len(lw_vals) > 1 or len(lane_vals) > 1:
            return [
                ValidationFindingCandidate(
                    rule_id=self.rule_id,
                    rule_name=self.rule_name,
                    validation_category=self.category,
                    validation_status="REVIEW_REQUIRED",
                    summary="Multiple conflicting width or lane-count values prevent single composition check.",
                    explanation="Resolve conflicting road_geometry values before evaluating width composition.",
                    tolerance=self.tolerance,
                    source_entity_ids=ids,
                    source_references=refs,
                    rule_version=self.rule_version,
                )
            ]

        cw_m = next(iter(cw_vals))
        lw_m = next(iter(lw_vals))
        n_lanes = next(iter(lane_vals))
        if cw_m <= 0 or lw_m <= 0 or n_lanes <= 0:
            return [
                ValidationFindingCandidate(
                    rule_id=self.rule_id,
                    rule_name=self.rule_name,
                    validation_category=self.category,
                    validation_status="REVIEW_REQUIRED",
                    summary="Non-positive width or lane count prevents cross-section composition check.",
                    explanation="Carriageway width, lane width, and number of lanes must all be > 0.",
                    observed_value=f"cw={cw_m:g} m, lw={lw_m:g} m, lanes={n_lanes:g}",
                    tolerance=self.tolerance,
                    source_entity_ids=ids,
                    source_references=refs,
                    rule_version=self.rule_version,
                )
            ]

        expected_cw = round(n_lanes * lw_m, 4)
        diff = round(abs(cw_m - expected_cw), 4)

        if diff <= 0.05:
            return [
                ValidationFindingCandidate(
                    rule_id=self.rule_id,
                    rule_name=self.rule_name,
                    validation_category=self.category,
                    validation_status="PASS",
                    summary=f"Carriageway width ({cw_m:g} m) matches {n_lanes:g} lanes x {lw_m:g} m ({expected_cw:g} m).",
                    explanation="Extracted carriageway width equals number_of_lanes multiplied by lane_width.",
                    expected_value=f"{expected_cw:g} m",
                    observed_value=f"{cw_m:g} m",
                    difference=f"{diff:g} m",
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
                summary=f"Carriageway width ({cw_m:g} m) differs from {n_lanes:g} x {lw_m:g} m ({expected_cw:g} m).",
                explanation="Reported carriageway width does not equal number_of_lanes multiplied by lane_width.",
                expected_value=f"{expected_cw:g} m",
                observed_value=f"{cw_m:g} m",
                difference=f"{diff:g} m",
                tolerance=self.tolerance,
                source_entity_ids=ids,
                source_references=refs,
                rule_version=self.rule_version,
            )
        ]
