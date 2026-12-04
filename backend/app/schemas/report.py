"""Pydantic DTOs for Stage 6 downloadable engineering review reports."""

from datetime import datetime
from pydantic import BaseModel, Field


class ReportDocumentInfo(BaseModel):
    """Document metadata header for generated reports."""

    document_id: str
    project_id: str | None = None
    original_filename: str
    document_type: str
    uploaded_at: datetime
    page_count: int
    table_count: int
    generated_at: datetime
    disclaimer: str


class ReportEvidenceItem(BaseModel):
    """Evidence record linked to an observation."""

    id: str
    document_id: str
    document_name: str
    page_number: int | None = None
    source_table_id: str | None = None
    source_row_index: int | None = None
    evidence_type: str
    evidence_role: str
    field_name: str
    raw_value: str
    normalized_value: str | None = None
    normalized_unit: str | None = None
    source_text: str
    extraction_method: str
    extraction_confidence: float


class ReportObservationItem(BaseModel):
    """Observation item with linked validation expected/observed values and evidences."""

    id: str
    observation_code: str
    title: str
    description: str
    observation_category: str
    severity: str
    observation_status: str
    rule_id: str
    rule_version: str
    expected_value: str | None = None
    observed_value: str | None = None
    difference: str | None = None
    technical_basis: str
    suggested_action: str
    confidence: float
    reviewed_at: datetime | None = None
    reviewer_comment: str | None = None
    resolution_note: str | None = None
    evidences: list[ReportEvidenceItem] = Field(default_factory=list)


class ReportValidationItem(BaseModel):
    """Persisted validation result row for the Excel Validation_Results sheet."""

    id: str
    project_id: str | None = None
    rule_id: str
    rule_name: str
    validation_category: str
    validation_status: str
    summary: str
    explanation: str = ""
    expected_value: str | None = None
    observed_value: str | None = None
    difference: str | None = None
    tolerance: str | None = None
    rule_version: str
    evaluated_at: datetime
    domain: str = "general"
    evaluation_type: str = "CONSISTENCY"
    evaluation_reason: str | None = None
    source_verification_status: str = "NOT_APPLICABLE"
    source_id: str | None = None
    standard_title: str | None = None
    standard_edition: str | None = None
    clause_reference: str | None = None
    evidence_document_ids: list[str] = Field(default_factory=list)
    evidence_pages: list[int] = Field(default_factory=list)


class ReportPayload(BaseModel):
    """Complete read-only report payload assembled from persisted Stage 2–5 records."""

    document: ReportDocumentInfo
    validation_counts_by_status: dict[str, int]
    validation_counts_by_category: dict[str, int]
    severity_counts: dict[str, int]
    review_status_counts: dict[str, int]
    applied_filters: dict[str, str]
    validations: list[ReportValidationItem]
    observations: list[ReportObservationItem]
