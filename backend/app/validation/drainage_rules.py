"""Drainage and culvert inventory consistency rules (no invented hydrological thresholds)."""

from collections import defaultdict

from app.models.extracted_entity import ExtractedEntityRecord
from app.validation.base import (
    ValidationContext,
    ValidationFindingCandidate,
    ValidationRule,
    build_source_reference,
    make_not_evaluated,
)
from app.validation.comparison import extract_structure_identifier


class DrainageInventoryConsistencyRule(ValidationRule):
    """Compare drainage/culvert structure counts and identifiers across DPR documents."""

    rule_id = "VAL-DRN-001"
    rule_name = "Drainage & Culvert Inventory Consistency"
    description = (
        "Reconciles culvert and drainage structure inventories across multiple DPR "
        "documents without inventing hydrological discharge or return-period criteria."
    )
    category = "drainage"
    domain = "drainage_hydraulics"
    rule_kind = "CONSISTENCY"
    applicable_entity_types = ("structure",)
    required_fields = ("highway_structure",)
    tolerance = "Exact identified culvert/drain count across documents"

    DRAINAGE_KEYWORDS = ("culvert", "drain", "causeway", "cd_work", "cross_drainage")

    def _is_drainage(self, ent: ExtractedEntityRecord) -> bool:
        sub = (ent.entity_subtype or "").lower()
        raw = (ent.raw_value or "").lower()
        return any(k in sub or k in raw for k in self.DRAINAGE_KEYWORDS)

    def evaluate(
        self,
        entities: list[ExtractedEntityRecord],
        context: ValidationContext,
    ) -> list[ValidationFindingCandidate]:
        drain_ents = [
            e for e in entities if e.entity_type == "structure" and self._is_drainage(e)
        ]
        if not drain_ents:
            return [
                make_not_evaluated(
                    self,
                    "No culvert or drainage structure entities were extracted.",
                )
            ]

        by_doc: dict[str, list[ExtractedEntityRecord]] = defaultdict(list)
        for ent in drain_ents:
            by_doc[ent.document_id].append(ent)

        if len(by_doc) < 2:
            return [
                make_not_evaluated(
                    self,
                    "Cross-document drainage inventory comparison requires drainage structures in at least two documents.",
                    entities=drain_ents,
                )
            ]

        doc_ident_sets: dict[str, set[str]] = {}
        unidentified_docs: list[str] = []
        for doc_id, ents in sorted(by_doc.items()):
            idents = {extract_structure_identifier(e) for e in ents}
            if None in idents:
                unidentified_docs.append(doc_id)
            doc_ident_sets[doc_id] = {i for i in idents if i is not None}

        refs = [build_source_reference(e) for e in drain_ents]
        ids = [e.id for e in drain_ents]

        if unidentified_docs:
            return [
                ValidationFindingCandidate(
                    rule_id=self.rule_id,
                    rule_name=self.rule_name,
                    validation_category=self.category,
                    validation_status="REVIEW_REQUIRED",
                    summary="Some drainage/culvert entries lack explicit identifiers across documents.",
                    explanation=(
                        "Cannot reconcile cross-document culvert inventory definitively when "
                        "entries lack explicit identifiers."
                    ),
                    observed_value=", ".join(
                        f"{d}: {len(by_doc[d])} entries" for d in sorted(by_doc)
                    ),
                    tolerance=self.tolerance,
                    source_entity_ids=ids,
                    source_references=refs,
                    rule_version=self.rule_version,
                )
            ]

        all_sets = list(doc_ident_sets.values())
        first_set = all_sets[0]
        if all(s == first_set for s in all_sets[1:]):
            return [
                ValidationFindingCandidate(
                    rule_id=self.rule_id,
                    rule_name=self.rule_name,
                    validation_category=self.category,
                    validation_status="PASS",
                    summary=f"Drainage/culvert inventory ({len(first_set)} identified structures) matches across {len(by_doc)} documents.",
                    explanation="All compared documents report the same set of identified drainage/culvert structures.",
                    expected_value=f"{sorted(first_set)}",
                    observed_value=f"{sorted(first_set)}",
                    difference="0 missing/extra identifiers",
                    tolerance=self.tolerance,
                    source_entity_ids=ids,
                    source_references=refs,
                    rule_version=self.rule_version,
                )
            ]

        union_set = set().union(*all_sets)
        missing_by_doc = {
            d: sorted(union_set - s) for d, s in sorted(doc_ident_sets.items()) if union_set - s
        }
        return [
            ValidationFindingCandidate(
                rule_id=self.rule_id,
                rule_name=self.rule_name,
                validation_category=self.category,
                validation_status="FAIL",
                summary=f"Cross-document drainage/culvert inventory mismatch across {len(by_doc)} documents.",
                explanation=f"Documents report differing sets of drainage/culvert IDs: missing per doc {missing_by_doc}.",
                expected_value=f"{sorted(union_set)}",
                observed_value=str({d: sorted(s) for d, s in sorted(doc_ident_sets.items())}),
                difference=str(missing_by_doc),
                tolerance=self.tolerance,
                source_entity_ids=ids,
                source_references=refs,
                rule_version=self.rule_version,
            )
        ]
