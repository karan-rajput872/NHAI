"""Pydantic schemas for Stage 4 cross-document and engineering validation."""

from datetime import datetime
from enum import Enum
from pydantic import BaseModel, ConfigDict, Field


class ValidationStatus(str, Enum):
    """Strict validation outcome statuses."""

    PASS = "PASS"
    FAIL = "FAIL"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    NOT_EVALUATED = "NOT_EVALUATED"
    ERROR = "ERROR"


class ValidationCategory(str, Enum):
    """Validation rule categories."""

    CHAINAGE = "chainage"
    GEOMETRY = "geometry"
    PAVEMENT = "pavement"
    STRUCTURE = "structure"
    BOQ = "boq"
    COST = "cost"
    ENGINEERING_REQUIREMENT = "engineering_requirement"


class SourceReference(BaseModel):
    """Exact source provenance pointer for a validation result."""

    entity_id: str
    document_id: str
    page_number: int | None = None
    source_table_id: str | None = None
    source_row_index: int | None = None
    field_name: str
    raw_value: str
    normalized_value: str | None = None
    normalized_unit: str | None = None
    source_text: str


class ExplicitRequirementInput(BaseModel):
    """Optional caller-supplied explicit standard requirement for evaluation."""

    source_id: str | None = None
    standard_name: str
    clause_reference: str
    version_or_year: str | None = None
    requirement_summary: str
    target_field: str
    min_value: float | None = None
    max_value: float | None = None
    expected_unit: str


class ValidationRunRequest(BaseModel):
    """Optional parameters for running validation on a document."""

    project_id: str | None = None
    related_document_ids: list[str] = Field(default_factory=list)
    explicit_requirements: list[ExplicitRequirementInput] = Field(default_factory=list)


class ValidationResultResponse(BaseModel):
    """Single persisted validation finding."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    document_id: str
    project_id: str | None = None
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
    source_entity_ids: list[str]
    source_references: list[SourceReference]
    rule_version: str
    evaluated_at: datetime
    attributes: dict | None = None


class ValidationListResponse(BaseModel):
    """Paginated list of validation results for a document."""

    document_id: str
    original_filename: str
    items: list[ValidationResultResponse]
    total_records: int
    page: int
    page_size: int
    total_pages: int


class ValidationSummaryResponse(BaseModel):
    """Aggregated counts by status and category for a document."""

    document_id: str
    original_filename: str
    total_results: int
    counts_by_status: dict[str, int]
    counts_by_category: dict[str, int]
    last_evaluated_at: datetime | None = None


class ValidationRunResponse(BaseModel):
    """Response returned after executing Stage 4 validation."""

    document_id: str
    original_filename: str
    compared_document_ids: list[str]
    total_rules_executed: int
    total_results_generated: int
    counts_by_status: dict[str, int]
    counts_by_category: dict[str, int]
    evaluated_at: datetime
