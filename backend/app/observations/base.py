"""Intermediate DTOs for Stage 5 observation generation."""

from dataclasses import dataclass, field


@dataclass
class EvidenceCandidate:
    """Intermediate evidence item before persistence."""

    validation_result_id: str | None
    source_entity_id: str | None
    document_id: str
    document_name: str
    page_number: int | None
    source_table_id: str | None
    source_row_index: int | None
    evidence_type: str
    field_name: str
    raw_value: str
    normalized_value: str | None
    normalized_unit: str | None
    source_text: str
    extraction_method: str
    extraction_confidence: float
    evidence_role: str


@dataclass
class SeverityClassification:
    """Deterministic severity policy outcome."""

    severity: str
    reason: str
    policy_version: str = "1.0.0"
    requires_officer_review: bool = True


@dataclass
class ObservationCandidate:
    """Intermediate review observation before persistence."""

    validation_result_id: str
    observation_code: str
    title: str
    description: str
    observation_category: str
    severity: str
    suggested_action: str
    technical_basis: str
    confidence: float
    rule_id: str
    rule_version: str
    attributes: dict = field(default_factory=dict)
    evidences: list[EvidenceCandidate] = field(default_factory=list)
