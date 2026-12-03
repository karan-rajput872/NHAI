"""Pydantic schemas for Stage 5 review observations, evidence, and human review workflow."""

from datetime import datetime
from enum import Enum
from pydantic import BaseModel, ConfigDict, Field


class SeverityLevel(str, Enum):
    """Triage severity levels (advisory triage aid, not an official engineering decision)."""

    CRITICAL = "CRITICAL"
    MAJOR = "MAJOR"
    MINOR = "MINOR"
    ADVISORY = "ADVISORY"


class ObservationStatus(str, Enum):
    """Human review lifecycle statuses."""

    PENDING_REVIEW = "PENDING_REVIEW"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    NEEDS_CLARIFICATION = "NEEDS_CLARIFICATION"
    RESOLVED = "RESOLVED"


class EvidenceRole(str, Enum):
    """Role played by a piece of evidence in an observation."""

    EXPECTED = "EXPECTED"
    OBSERVED = "OBSERVED"
    SUPPORTING = "SUPPORTING"
    CONTRADICTING = "CONTRADICTING"
    REQUIREMENT = "REQUIREMENT"


class ObservationEvidenceResponse(BaseModel):
    """Single source evidence item attached to an observation."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    observation_id: str
    validation_result_id: str | None = None
    source_entity_id: str | None = None
    document_id: str
    document_name: str
    page_number: int | None = None
    source_table_id: str | None = None
    source_row_index: int | None = None
    evidence_type: str
    field_name: str
    raw_value: str
    normalized_value: str | None = None
    normalized_unit: str | None = None
    source_text: str
    extraction_method: str
    extraction_confidence: float = Field(..., ge=0.0, le=1.0)
    evidence_role: str


class ObservationResponse(BaseModel):
    """Review observation summary row."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    document_id: str
    validation_result_id: str | None = None
    observation_code: str
    title: str
    description: str
    observation_category: str
    severity: str
    observation_status: str
    suggested_action: str
    technical_basis: str
    confidence: float = Field(..., ge=0.0, le=1.0)
    rule_id: str
    rule_version: str
    created_at: datetime
    updated_at: datetime
    reviewed_at: datetime | None = None
    reviewer_comment: str | None = None
    resolution_note: str | None = None
    attributes: dict | None = None


class ObservationDetailResponse(ObservationResponse):
    """Observation with full attached evidence records."""

    evidences: list[ObservationEvidenceResponse] = Field(default_factory=list)


class ObservationListResponse(BaseModel):
    """Paginated list of review observations."""

    document_id: str
    original_filename: str
    items: list[ObservationResponse]
    total_records: int
    page: int
    page_size: int
    total_pages: int


class ObservationSummaryResponse(BaseModel):
    """Aggregated counts by severity, review status, and category."""

    document_id: str
    original_filename: str
    total_observations: int
    counts_by_severity: dict[str, int]
    counts_by_status: dict[str, int]
    counts_by_category: dict[str, int]
    last_generated_at: datetime | None = None


class ObservationGenerateResponse(BaseModel):
    """Result of generating observations from persisted validation results."""

    document_id: str
    original_filename: str
    total_validation_results_inspected: int
    observations_generated: int
    evidences_created: int
    preserved_reviewed_observations: int
    counts_by_severity: dict[str, int]
    counts_by_status: dict[str, int]
    generated_at: datetime


class ObservationReviewRequest(BaseModel):
    """Human officer review transition request."""

    target_status: ObservationStatus
    reviewer_comment: str | None = Field(default=None, max_length=2000)
    resolution_note: str | None = Field(default=None, max_length=2000)
