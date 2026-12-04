"""Chainage consistency validation rules."""

from collections import defaultdict

from app.models.extracted_entity import ExtractedEntityRecord
from app.validation.base import (
    ValidationContext,
    ValidationFindingCandidate,
    ValidationRule,
    build_source_reference,
    make_not_evaluated,
)
from app.validation.comparison import group_structures_by_identity, parse_float


class ChainageRangeConsistencyRule(ValidationRule):
    """Validate extracted chainage ranges for monotonic direction and cross-reference consistency."""

    rule_id = "VAL-CH-001"
    rule_name = "Chainage Range Order and Consistency"
    description = "Verifies that chainage ranges have end >= start and flags differing ranges for review."
    category = "chainage"
    domain = "road_geometry"
    rule_kind = "CONSISTENCY"
    applicable_entity_types = ("chainage",)
    required_fields = ("chainage_range",)
    tolerance = "0 m (exact)"

    def evaluate(
        self,
        entities: list[ExtractedEntityRecord],
        context: ValidationContext,
    ) -> list[ValidationFindingCandidate]:
        ranges = [
            e
            for e in entities
            if e.entity_type == "chainage" and e.entity_subtype == "chainage_range"
        ]
        if not ranges:
            return [
                make_not_evaluated(
                    self,
                    "No chainage_range entities were extracted from the document.",
                )
            ]

        findings: list[ValidationFindingCandidate] = []
        valid_ranges: list[tuple[ExtractedEntityRecord, int, int]] = []

        for r in ranges:
            attrs = r.attributes or {}
            start_m = attrs.get("start_m")
            end_m = attrs.get("end_m")
            if start_m is None or end_m is None:
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="REVIEW_REQUIRED",
                        summary="Chainage range lacks normalized start/end bounds.",
                        explanation="Unable to compare chainage range because start_m or end_m is missing.",
                        observed_value=r.raw_value,
                        tolerance=self.tolerance,
                        source_entity_ids=[r.id],
                        source_references=[build_source_reference(r)],
                        rule_version=self.rule_version,
                    )
                )
                continue

            s_val, e_val = int(start_m), int(end_m)
            if e_val < s_val:
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="FAIL",
                        summary=f"Reversed chainage range detected: {r.raw_value}.",
                        explanation=f"End chainage ({e_val} m) is less than start chainage ({s_val} m).",
                        expected_value=f">= {s_val} m",
                        observed_value=f"{e_val} m",
                        difference=f"{e_val - s_val} m",
                        tolerance=self.tolerance,
                        source_entity_ids=[r.id],
                        source_references=[build_source_reference(r)],
                        rule_version=self.rule_version,
                    )
                )
            else:
                valid_ranges.append((r, s_val, e_val))

        if valid_ranges:
            distinct = {(s, e) for _, s, e in valid_ranges}
            refs = [build_source_reference(r) for r, _, _ in valid_ranges]
            ids = [r.id for r, _, _ in valid_ranges]
            if len(distinct) == 1:
                s0, e0 = next(iter(distinct))
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="PASS",
                        summary=f"All {len(valid_ranges)} chainage range(s) are consistent ({s0} m to {e0} m).",
                        explanation="Extracted chainage ranges have valid direction and matching bounds.",
                        expected_value=f"{s0}-{e0} m",
                        observed_value=f"{s0}-{e0} m",
                        difference="0 m",
                        tolerance=self.tolerance,
                        source_entity_ids=ids,
                        source_references=refs,
                        rule_version=self.rule_version,
                    )
                )
            else:
                observed_list = ", ".join(r.raw_value for r, _, _ in valid_ranges)
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="REVIEW_REQUIRED",
                        summary="Multiple distinct chainage ranges found across document.",
                        explanation="Different chainage ranges may represent sub-sections or conflicting project limits; manual review required.",
                        observed_value=observed_list,
                        tolerance=self.tolerance,
                        source_entity_ids=ids,
                        source_references=refs,
                        rule_version=self.rule_version,
                    )
                )

        return findings


class StructureChainageConsistencyRule(ValidationRule):
    """Compare chainages across conservatively matched highway structures."""

    rule_id = "VAL-CH-002"
    rule_name = "Structure Chainage Consistency"
    description = "Compares chainage values for structures matched by subtype and explicit identifier."
    category = "chainage"
    domain = "road_geometry"
    rule_kind = "CONSISTENCY"
    applicable_entity_types = ("structure",)
    required_fields = ("highway_structure",)
    tolerance = "0 m (configurable via chainage_tolerance_m)"

    def evaluate(
        self,
        entities: list[ExtractedEntityRecord],
        context: ValidationContext,
    ) -> list[ValidationFindingCandidate]:
        structures = [e for e in entities if e.entity_type == "structure"]
        if not structures:
            return [
                make_not_evaluated(
                    self,
                    "No structure entities were extracted for chainage comparison.",
                )
            ]

        grouped, unidentified = group_structures_by_identity(structures)
        findings: list[ValidationFindingCandidate] = []

        for key, group in grouped.items():
            if len(group) < 2:
                continue

            with_ch = []
            without_ch = []
            for ent in group:
                ch_m = parse_float((ent.attributes or {}).get("chainage_m"))
                if ch_m is not None:
                    with_ch.append((ent, int(ch_m)))
                else:
                    without_ch.append(ent)

            refs = [build_source_reference(e) for e in group]
            ids = [e.id for e in group]

            if without_ch and with_ch:
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="REVIEW_REQUIRED",
                        summary=f"Matched structure {key} is missing chainage in one or more references.",
                        explanation="Cannot verify chainage consistency because at least one matched occurrence lacks a chainage.",
                        observed_value=", ".join(e.raw_value for e in group),
                        tolerance=f"{context.chainage_tolerance_m} m",
                        source_entity_ids=ids,
                        source_references=refs,
                        rule_version=self.rule_version,
                        attributes={"match_key": key, "match_reason": "subtype + explicit identifier"},
                    )
                )
                continue

            if len(with_ch) >= 2:
                vals = [v for _, v in with_ch]
                spread = max(vals) - min(vals)
                if spread <= context.chainage_tolerance_m:
                    findings.append(
                        ValidationFindingCandidate(
                            rule_id=self.rule_id,
                            rule_name=self.rule_name,
                            validation_category=self.category,
                            validation_status="PASS",
                            summary=f"Structure {key} chainage is consistent at {vals[0]} m.",
                            explanation="All matched references report the same chainage within tolerance.",
                            expected_value=f"{vals[0]} m",
                            observed_value=f"{vals[0]} m",
                            difference=f"{spread} m",
                            tolerance=f"{context.chainage_tolerance_m} m",
                            source_entity_ids=ids,
                            source_references=refs,
                            rule_version=self.rule_version,
                            attributes={"match_key": key, "match_reason": "subtype + explicit identifier"},
                        )
                    )
                else:
                    findings.append(
                        ValidationFindingCandidate(
                            rule_id=self.rule_id,
                            rule_name=self.rule_name,
                            validation_category=self.category,
                            validation_status="FAIL",
                            summary=f"Chainage mismatch for structure {key}: {min(vals)} m vs {max(vals)} m.",
                            explanation="Matched structure references report conflicting chainages exceeding tolerance.",
                            expected_value=f"{min(vals)} m",
                            observed_value=f"{max(vals)} m",
                            difference=f"{spread} m",
                            tolerance=f"{context.chainage_tolerance_m} m",
                            source_entity_ids=ids,
                            source_references=refs,
                            rule_version=self.rule_version,
                            attributes={"match_key": key, "match_reason": "subtype + explicit identifier"},
                        )
                    )

        # Unidentified structures of the same subtype with multiple occurrences cannot be safely merged
        by_subtype: dict[str, list[ExtractedEntityRecord]] = defaultdict(list)
        for ent in unidentified:
            by_subtype[(ent.entity_subtype or "structure").lower()].append(ent)

        for subtype, ents in by_subtype.items():
            if len(ents) >= 2:
                distinct_ch = {
                    (ent.attributes or {}).get("chainage_m")
                    for ent in ents
                    if (ent.attributes or {}).get("chainage_m") is not None
                }
                if len(distinct_ch) >= 2:
                    findings.append(
                        ValidationFindingCandidate(
                            rule_id=self.rule_id,
                            rule_name=self.rule_name,
                            validation_category=self.category,
                            validation_status="REVIEW_REQUIRED",
                            summary=f"Multiple unlabelled '{subtype}' entries with different chainages.",
                            explanation="Structures lack unique identifiers; cannot determine whether they are distinct structures or a chainage conflict.",
                            observed_value=", ".join(e.raw_value for e in ents),
                            tolerance=f"{context.chainage_tolerance_m} m",
                            source_entity_ids=[e.id for e in ents],
                            source_references=[build_source_reference(e) for e in ents],
                            rule_version=self.rule_version,
                            attributes={"match_reason": "unidentified_same_subtype"},
                        )
                    )

        if not findings:
            return [
                make_not_evaluated(
                    self,
                    "No comparable multi-occurrence structure chainages were found.",
                    entities=structures,
                )
            ]

        return findings


class ChainageProjectLengthConsistencyRule(ValidationRule):
    """Compare total chainage span (end - start) against extracted project length."""

    rule_id = "VAL-CH-003"
    rule_name = "Chainage Span vs Project Length Consistency"
    description = (
        "Compares overall project chainage span against extracted project_length "
        "in metres across sections and documents."
    )
    category = "chainage"
    domain = "road_geometry"
    rule_kind = "CONSISTENCY"
    applicable_entity_types = ("chainage", "project_metadata", "road_geometry")
    required_fields = ("chainage_range", "project_length")
    tolerance = "10 m"

    def evaluate(
        self,
        entities: list[ExtractedEntityRecord],
        context: ValidationContext,
    ) -> list[ValidationFindingCandidate]:
        ranges = [
            e
            for e in entities
            if e.entity_type == "chainage"
            and e.entity_subtype == "chainage_range"
            and (e.attributes or {}).get("start_m") is not None
            and (e.attributes or {}).get("end_m") is not None
        ]
        lengths = [
            e
            for e in entities
            if (e.entity_type == "project_metadata" and e.entity_subtype == "project_length")
            or (e.entity_type == "road_geometry" and e.field_name == "road_length")
        ]

        if not ranges or not lengths:
            return [
                make_not_evaluated(
                    self,
                    "Requires both a normalized chainage_range and an extracted project_length/road_length.",
                    entities=ranges + lengths,
                )
            ]

        from app.validation.comparison import convert_to_canonical_unit

        span_start = min(float((e.attributes or {})["start_m"]) for e in ranges)
        span_end = max(float((e.attributes or {})["end_m"]) for e in ranges)
        chainage_span_m = span_end - span_start
        if chainage_span_m <= 0:
            return [
                ValidationFindingCandidate(
                    rule_id=self.rule_id,
                    rule_name=self.rule_name,
                    validation_category=self.category,
                    validation_status="REVIEW_REQUIRED",
                    summary="Chainage span is non-positive; cannot compare against project length.",
                    explanation=f"Computed overall chainage span {span_start:g} m to {span_end:g} m is <= 0.",
                    observed_value=f"{chainage_span_m:g} m",
                    tolerance=f"{max(10, context.chainage_tolerance_m)} m",
                    source_entity_ids=[e.id for e in ranges],
                    source_references=[build_source_reference(e) for e in ranges],
                    rule_version=self.rule_version,
                )
            ]

        tol_m = max(10.0, float(context.chainage_tolerance_m))
        findings: list[ValidationFindingCandidate] = []
        for len_ent in lengths:
            conv = convert_to_canonical_unit(len_ent.normalized_value, len_ent.normalized_unit)
            if conv is None or conv[1] != "metres":
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="REVIEW_REQUIRED",
                        summary="Extracted project length lacks a convertible length unit.",
                        explanation="Cannot compare project length against chainage span without metre normalization.",
                        observed_value=f"{len_ent.raw_value} ({len_ent.normalized_unit or 'no unit'})",
                        tolerance=f"{tol_m:g} m",
                        source_entity_ids=[len_ent.id],
                        source_references=[build_source_reference(len_ent)],
                        rule_version=self.rule_version,
                    )
                )
                continue

            length_m = conv[0]
            diff_m = abs(chainage_span_m - length_m)
            involved = ranges + [len_ent]
            refs = [build_source_reference(e) for e in involved]
            ids = [e.id for e in involved]

            if diff_m <= tol_m:
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="PASS",
                        summary=f"Project length ({length_m:g} m) matches chainage span ({chainage_span_m:g} m).",
                        explanation="Normalized project length agrees with overall chainage span within tolerance.",
                        expected_value=f"{chainage_span_m:g} m",
                        observed_value=f"{length_m:g} m",
                        difference=f"{diff_m:g} m",
                        tolerance=f"{tol_m:g} m",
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
                        summary=f"Project length ({length_m:g} m) differs from chainage span ({chainage_span_m:g} m) by {diff_m:g} m.",
                        explanation="Extracted project/road length does not match the overall chainage span (end - start).",
                        expected_value=f"{chainage_span_m:g} m",
                        observed_value=f"{length_m:g} m",
                        difference=f"{diff_m:g} m",
                        tolerance=f"{tol_m:g} m",
                        source_entity_ids=ids,
                        source_references=refs,
                        rule_version=self.rule_version,
                    )
                )
        return findings
