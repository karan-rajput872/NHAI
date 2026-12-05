"""Pydantic schemas for Stage 3 structured highway entity extraction."""

from datetime import datetime
from enum import Enum
from pydantic import BaseModel, ConfigDict, Field


class EntityType(str, Enum):
    """Supported highway engineering extraction categories."""

    PROJECT_METADATA = "project_metadata"
    CHAINAGE = "chainage"
    ROAD_GEOMETRY = "road_geometry"
    PAVEMENT_DESIGN = "pavement_design"
    STRUCTURE = "structure"
    BOQ_SCHEDULE = "boq_schedule"
    COST_ESTIMATE = "cost_estimate"
    TRAFFIC_SURVEY = "traffic_survey"


class EntityExtractionStatus(str, Enum):
    """Extraction quality/certainty status for a single extracted entity."""

    EXTRACTED = "extracted"
    PARTIAL = "partial"
    AMBIGUOUS = "ambiguous"
    NEEDS_OCR = "needs_ocr"
    ERROR = "error"


class ExtractionRunStatus(str, Enum):
    """Overall status for a document extraction run."""

    COMPLETED = "completed"
    PARTIAL = "partial"
    NOT_FOUND = "not_found"
    NEEDS_OCR = "needs_ocr"
    FAILED = "failed"


class ExtractedEntityResponse(BaseModel):
    """Structured extracted entity with full document/page/table provenance."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    document_id: str
    entity_type: str
    entity_subtype: str | None = None
    field_name: str
    raw_value: str
    normalized_value: str | None = None
    normalized_unit: str | None = None
    attributes: dict | None = None
    page_number: int | None = None
    source_table_id: str | None = None
    source_row_index: int | None = None
    source_text: str
    extraction_method: str
    confidence: float = Field(..., ge=0.0, le=1.0)
    extraction_status: str
    created_at: datetime
    updated_at: datetime


class ExtractionListResponse(BaseModel):
    """Paginated list of extracted entities for a document."""

    document_id: str
    original_filename: str
    items: list[ExtractedEntityResponse]
    total_records: int
    page: int
    page_size: int
    total_pages: int


class ExtractionSummaryResponse(BaseModel):
    """Aggregated counts and diagnostics for extracted entities of a document."""

    document_id: str
    original_filename: str
    total_entities: int
    counts_by_type: dict[str, int]
    counts_by_status: dict[str, int]
    pages_needing_ocr: int
    overall_status: ExtractionRunStatus
    last_extracted_at: datetime | None = None


class ProjectExtractedEntityItem(ExtractedEntityResponse):
    """Extracted entity enriched with its source document's original filename."""

    original_filename: str


class ProjectExtractionResponse(BaseModel):
    """Aggregated structured extraction payload across all documents in a project."""

    project_id: str
    project_name: str
    total_documents: int
    documents_extracted: int
    total_entities: int
    updated_at: datetime | None = None
    items: list[ProjectExtractedEntityItem]


class ExtractionRunResponse(BaseModel):
    """Response returned after executing Stage 3 extraction on a document."""

    document_id: str
    original_filename: str
    overall_status: ExtractionRunStatus
    total_entities_extracted: int
    counts_by_type: dict[str, int]
    counts_by_status: dict[str, int]
    pages_inspected: int
    tables_inspected: int
    pages_needing_ocr: int
    warnings: list[str] = Field(default_factory=list)
    extracted_at: datetime
