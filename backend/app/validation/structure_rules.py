"""Structure dimension and attribute consistency validation rules."""

from app.models.extracted_entity import ExtractedEntityRecord
from app.validation.base import (
    ValidationContext,
    ValidationFindingCandidate,
    ValidationRule,
    build_source_reference,
    make_not_evaluated,
)
from app.validation.comparison import (
    MatchClassification,
    group_structures_by_identity,
    match_structures_conservatively,
)


class StructureDimensionConsistencyRule(ValidationRule):
    """Compare dimensions (span, length, width, height, openings) for matched structures."""

    rule_id = "VAL-STR-001"
    rule_name = "Structure Dimension Consistency"
    description = "Compares span, length, width, height, and openings across conservatively matched structures."
    category = "structure"
    domain = "structures_geotechnical"
    rule_kind = "CONSISTENCY"
    applicable_entity_types = ("structure",)
    required_fields = ("highway_structure",)
    tolerance = "Exact normalized dimension match"

    DIMENSION_KEYS = ("span", "length", "width", "height", "openings")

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
                    "No structure entities were extracted from the document.",
                )
            ]

        grouped, unidentified = group_structures_by_identity(structures)
        findings: list[ValidationFindingCandidate] = []

        for key, group in sorted(grouped.items()):
            if len(group) < 2:
                continue

            refs = [build_source_reference(e) for e in group]
            ids = [e.id for e in group]
            conflicts: list[str] = []
            compared_dims = 0

            for dim_key in self.DIMENSION_KEYS:
                vals = [
                    " ".join(str((e.attributes or {}).get(dim_key)).lower().split())
                    for e in group
                    if (e.attributes or {}).get(dim_key) is not None
                ]
                if len(vals) >= 2:
                    compared_dims += 1
                    if len(set(vals)) > 1:
                        conflicts.append(f"{dim_key}: {' vs '.join(sorted(set(vals)))}")

            if conflicts:
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="FAIL",
                        summary=f"Conflicting dimensions for structure {key}.",
                        explanation=f"Matched structure {key} has conflicting dimensions: {'; '.join(conflicts)}.",
                        observed_value="; ".join(conflicts),
                        tolerance=self.tolerance,
                        source_entity_ids=ids,
                        source_references=refs,
                        rule_version=self.rule_version,
                        attributes={"match_key": key, "match_reason": "subtype + explicit identifier"},
                    )
                )
            elif compared_dims > 0:
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="PASS",
                        summary=f"Dimensions for matched structure {key} are consistent.",
                        explanation=f"Verified {compared_dims} shared dimension attribute(s) across {len(group)} references.",
                        tolerance=self.tolerance,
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
                        validation_status="REVIEW_REQUIRED",
                        summary=f"Matched structure {key} lacks overlapping dimension attributes.",
                        explanation="Matched references do not share comparable dimension fields (span/length/width/height/openings).",
                        tolerance=self.tolerance,
                        source_entity_ids=ids,
                        source_references=refs,
                        rule_version=self.rule_version,
                        attributes={"match_key": key},
                    )
                )

        if not findings and unidentified:
            return [
                ValidationFindingCandidate(
                    rule_id=self.rule_id,
                    rule_name=self.rule_name,
                    validation_category=self.category,
                    validation_status="REVIEW_REQUIRED",
                    summary="Structures lack explicit identifiers for cross-reference matching.",
                    explanation="Unidentified structures were not auto-matched to avoid false comparisons.",
                    observed_value=f"{len(unidentified)} unlabelled structure(s)",
                    tolerance=self.tolerance,
                    source_entity_ids=[e.id for e in unidentified],
                    source_references=[build_source_reference(e) for e in unidentified],
                    rule_version=self.rule_version,
                )
            ]

        return findings


class StructureMatchReconciliationRule(ValidationRule):
    """Reconcile structure references across documents and flag ambiguous/possible matches safely."""

    rule_id = "VAL-STR-002"
    rule_name = "Structure Schedule Cross-Reference & Ambiguity Reconciliation"
    description = (
        "Evaluates cross-document structure matching using CONFIDENT_MATCH, "
        "POSSIBLE_MATCH, AMBIGUOUS_MATCH, and NO_MATCH classifications without "
        "silently merging unlabelled structures."
    )
    category = "structure"
    domain = "structures_geotechnical"
    rule_kind = "CONSISTENCY"
    applicable_entity_types = ("structure",)
    required_fields = ("highway_structure",)
    tolerance = "Exact identifier and subtype match"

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
                    "No structure entities were extracted for cross-reference reconciliation.",
                )
            ]

        match_groups = match_structures_conservatively(structures)
        findings: list[ValidationFindingCandidate] = []

        for grp in match_groups:
            refs = [build_source_reference(e) for e in grp.entities]
            ids = [e.id for e in grp.entities]

            if grp.classification == MatchClassification.AMBIGUOUS_MATCH:
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="REVIEW_REQUIRED",
                        summary=f"Ambiguous structure match for '{grp.match_key}'.",
                        explanation=grp.reason,
                        observed_value=", ".join(e.raw_value for e in grp.entities),
                        tolerance=self.tolerance,
                        source_entity_ids=ids,
                        source_references=refs,
                        rule_version=self.rule_version,
                        attributes={
                            "match_classification": grp.classification.value,
                            "match_key": grp.match_key,
                        },
                    )
                )
            elif grp.classification == MatchClassification.POSSIBLE_MATCH:
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="REVIEW_REQUIRED",
                        summary=f"Possible unlabelled structure match near '{grp.match_key}'.",
                        explanation=grp.reason,
                        observed_value=", ".join(e.raw_value for e in grp.entities),
                        tolerance=self.tolerance,
                        source_entity_ids=ids,
                        source_references=refs,
                        rule_version=self.rule_version,
                        attributes={
                            "match_classification": grp.classification.value,
                            "match_key": grp.match_key,
                        },
                    )
                )
            elif grp.classification == MatchClassification.CONFIDENT_MATCH:
                findings.append(
                    ValidationFindingCandidate(
                        rule_id=self.rule_id,
                        rule_name=self.rule_name,
                        validation_category=self.category,
                        validation_status="PASS",
                        summary=f"Confident cross-reference match for '{grp.match_key}' across {len(grp.entities)} entries.",
                        explanation=grp.reason,
                        expected_value=grp.match_key,
                        observed_value=f"{len(grp.entities)} matched records",
                        tolerance=self.tolerance,
                        source_entity_ids=ids,
                        source_references=refs,
                        rule_version=self.rule_version,
                        attributes={
                            "match_classification": grp.classification.value,
                            "match_key": grp.match_key,
                        },
                    )
                )

        if not findings:
            return [
                make_not_evaluated(
                    self,
                    "No multi-occurrence or ambiguous structure matches found across sections/documents.",
                    entities=structures,
                )
            ]

        return findings
