"""Base classes, context, evaluation trace, and provenance helpers for Stage 4 validation."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from app.models.extracted_entity import ExtractedEntityRecord
from app.schemas.validation import ExplicitRequirementInput

if TYPE_CHECKING:
    from app.models.standard_source import StandardSourceRecord


@dataclass
class ValidationFindingCandidate:
    """Intermediate validation result before database persistence."""

    rule_id: str
    rule_name: str
    validation_category: str
    validation_status: str
    summary: str
    explanation: str
    expected_value: str | None = None
    observed_value: str | None = None
    difference: str | None = None
    tolerance: str | None = None
    source_entity_ids: list[str] = field(default_factory=list)
    source_references: list[dict] = field(default_factory=list)
    rule_version: str = "1.0.0"
    attributes: dict | None = None


@dataclass
class ValidationContext:
    """Execution context passed to all validation rules."""

    primary_document_id: str
    compared_document_ids: list[str]
    explicit_requirements: list[ExplicitRequirementInput] = field(default_factory=list)
    chainage_tolerance_m: int = 0
    amount_tolerance_inr: float = 0.01
    project_id: str | None = None
    document_type: str | None = None
    registered_sources: dict[str, "StandardSourceRecord"] = field(default_factory=dict)
    min_entity_confidence: float = 0.65


def build_source_reference(entity: ExtractedEntityRecord) -> dict:
    """Build a standardized provenance dict from an ExtractedEntityRecord."""
    attrs = entity.attributes or {}
    return {
        "entity_id": entity.id,
        "document_id": entity.document_id,
        "page_number": entity.page_number,
        "source_table_id": entity.source_table_id,
        "source_row_index": entity.source_row_index,
        "field_name": entity.field_name,
        "raw_value": entity.raw_value,
        "normalized_value": entity.normalized_value,
        "original_unit": attrs.get("original_unit") or attrs.get("unit") or entity.normalized_unit,
        "normalized_unit": entity.normalized_unit,
        "extraction_method": entity.extraction_method,
        "confidence": float(entity.confidence) if entity.confidence is not None else None,
        "source_text": entity.source_text,
    }


def build_source_snapshot(src: "StandardSourceRecord") -> dict:
    """Capture an immutable snapshot of a standard source at evaluation time."""
    return {
        "source_id": src.id,
        "source_code": src.source_code,
        "authority": src.authority,
        "document_title": src.document_title,
        "document_code": src.document_code,
        "edition": src.edition,
        "revision": src.revision,
        "publication_year": src.publication_year,
        "clause_reference": src.clause_reference,
        "page_reference": src.page_reference,
        "verification_status": src.verification_status,
        "verified_by": src.verified_by,
        "verified_at": src.verified_at.isoformat() if src.verified_at else None,
    }


def build_evaluation_trace(
    *,
    rule: "ValidationRule",
    finding: ValidationFindingCandidate,
    context: ValidationContext,
    source_verification_status: str = "NOT_APPLICABLE",
    evaluation_reason: str | None = None,
    applicability_status: str = "APPLICABLE",
    applicability_reason: str | None = None,
    source_snapshot: dict | None = None,
    comparison_method: str | None = None,
) -> dict:
    """Construct a structured, auditable evaluation trace for persistence and reporting."""
    attrs = finding.attributes or {}
    snap = attrs.get("source_snapshot", source_snapshot)
    resolved_source_ids = (
        attrs.get("source_ids")
        or ([snap["source_id"]] if isinstance(snap, dict) and snap.get("source_id") else None)
        or list(rule.required_source_ids)
    )
    return {
        "evaluation_type": attrs.get("evaluation_type") or rule.rule_kind,
        "rule_kind": rule.rule_kind,
        "rule_version": finding.rule_version or rule.rule_version,
        "domain": rule.domain,
        "project_id": context.project_id,
        "source_ids": resolved_source_ids,
        "source_verification_status": attrs.get(
            "source_verification_status", source_verification_status
        ),
        "source_snapshot": snap,
        "standard_title": (source_snapshot or {}).get("document_title")
        or attrs.get("standard_name"),
        "standard_edition": (source_snapshot or {}).get("edition")
        or attrs.get("version_or_year"),
        "clause_reference": (source_snapshot or {}).get("clause_reference")
        or attrs.get("clause_reference"),
        "applicability_status": applicability_status,
        "applicability_reason": applicability_reason,
        "validation_scope": (
            "cross_document"
            if len({r.get("document_id") for r in (finding.source_references or []) if r.get("document_id")}) > 1
            else ("project_wide" if len(context.compared_document_ids) > 1 else "single_document")
        ),
        "primary_document_id": context.primary_document_id,
        "compared_document_ids": list(context.compared_document_ids),
        "contributing_document_ids": sorted(
            {r.get("document_id") for r in (finding.source_references or []) if r.get("document_id")}
        ),
        "inputs_used": [
            {
                "entity_id": r.get("entity_id"),
                "document_id": r.get("document_id"),
                "page_number": r.get("page_number"),
                "field_name": r.get("field_name"),
                "raw_value": r.get("raw_value"),
                "normalized_value": r.get("normalized_value"),
                "original_unit": r.get("original_unit"),
                "normalized_unit": r.get("normalized_unit"),
                "extraction_method": r.get("extraction_method"),
                "confidence": r.get("confidence"),
            }
            for r in (finding.source_references or [])
        ],
        "comparison_method": comparison_method or rule.rule_kind.lower(),
        "expected_value": finding.expected_value,
        "observed_value": finding.observed_value,
        "difference": finding.difference,
        "tolerance": finding.tolerance,
        "evaluation_reason": attrs.get("evaluation_reason")
        or evaluation_reason
        or finding.validation_status,
        "confidence_assessment": attrs.get("confidence_assessment"),
        "explanation": finding.explanation,
    }


def make_not_evaluated(
    rule: "ValidationRule",
    reason: str,
    entities: list[ExtractedEntityRecord] | None = None,
    evaluation_reason: str = "MISSING_INPUTS",
    source_verification_status: str = "NOT_APPLICABLE",
) -> ValidationFindingCandidate:
    """Construct a standardized NOT_EVALUATED finding when required inputs or sources are absent."""
    ents = entities or []
    return ValidationFindingCandidate(
        rule_id=rule.rule_id,
        rule_name=rule.rule_name,
        validation_category=rule.category,
        validation_status="NOT_EVALUATED",
        summary=f"{rule.rule_name}: not evaluated.",
        explanation=reason,
        tolerance=rule.tolerance,
        source_entity_ids=[e.id for e in ents],
        source_references=[build_source_reference(e) for e in ents],
        rule_version=rule.rule_version,
        attributes={
            "evaluation_reason": evaluation_reason,
            "source_verification_status": source_verification_status,
        },
    )


class ValidationRule(ABC):
    """Abstract base class for deterministic DPR validation and compliance rules."""

    rule_id: str
    rule_name: str
    description: str
    category: str
    applicable_entity_types: tuple[str, ...]
    required_fields: tuple[str, ...]
    rule_version: str = "1.0.0"
    tolerance: str | None = None
    domain: str = "general"
    rule_kind: str = "CONSISTENCY"
    required_source_ids: tuple[str, ...] = ()
    applicable_document_types: tuple[str, ...] = ()
    is_active: bool = True

    @abstractmethod
    def evaluate(
        self,
        entities: list[ExtractedEntityRecord],
        context: ValidationContext,
    ) -> list[ValidationFindingCandidate]:
        """Evaluate the rule deterministically over extracted entities."""
