"""Base classes, context, and provenance helpers for Stage 4 validation rules."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from app.models.extracted_entity import ExtractedEntityRecord
from app.schemas.validation import ExplicitRequirementInput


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


def build_source_reference(entity: ExtractedEntityRecord) -> dict:
    """Build a standardized provenance dict from an ExtractedEntityRecord."""
    return {
        "entity_id": entity.id,
        "document_id": entity.document_id,
        "page_number": entity.page_number,
        "source_table_id": entity.source_table_id,
        "source_row_index": entity.source_row_index,
        "field_name": entity.field_name,
        "raw_value": entity.raw_value,
        "normalized_value": entity.normalized_value,
        "normalized_unit": entity.normalized_unit,
        "source_text": entity.source_text,
    }


def make_not_evaluated(
    rule: "ValidationRule",
    reason: str,
    entities: list[ExtractedEntityRecord] | None = None,
) -> ValidationFindingCandidate:
    """Construct a standardized NOT_EVALUATED finding when required inputs are absent."""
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
    )


class ValidationRule(ABC):
    """Abstract base class for deterministic DPR validation rules."""

    rule_id: str
    rule_name: str
    description: str
    category: str
    applicable_entity_types: tuple[str, ...]
    required_fields: tuple[str, ...]
    rule_version: str = "1.0.0"
    tolerance: str | None = None

    @abstractmethod
    def evaluate(
        self,
        entities: list[ExtractedEntityRecord],
        context: ValidationContext,
    ) -> list[ValidationFindingCandidate]:
        """Evaluate the rule deterministically over extracted entities."""
