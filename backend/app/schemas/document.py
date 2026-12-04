"""Pydantic schemas for documents, health check, and Stage 1 compatibility."""

from datetime import datetime
from enum import Enum
from pydantic import BaseModel, ConfigDict, Field


class DocumentType(str, Enum):
    """Supported DPR document categories."""

    REPORT = "report"
    SCHEDULE = "schedule"
    DRAWING = "drawing"
    BOQ = "boq"
    ESTIMATE = "estimate"
    OTHER = "other"


class DocumentStatus(str, Enum):
    """Document processing lifecycle states."""

    UPLOADED = "uploaded"
    PROCESSING = "processing"
    COMPLETED = "completed"
    COMPLETED_WITH_WARNINGS = "completed_with_warnings"
    FAILED = "failed"


class HealthResponse(BaseModel):
    """Health check response payload."""

    status: str = Field(..., examples=["ok"])
    database: str = Field(default="ok", examples=["ok", "unavailable"])
    service: str
    version: str
    environment: str
    timestamp: str


class PageText(BaseModel):
    """Stage 1 page-level text payload."""

    page_number: int = Field(..., ge=1)
    text: str
    char_count: int = Field(..., ge=0)


class DocumentProcessResponse(BaseModel):
    """Stage 1 backward-compatible PDF text extraction response."""

    document_name: str
    file_size_bytes: int = Field(..., ge=1)
    page_count: int = Field(..., ge=1)
    total_characters: int = Field(..., ge=0)
    pages: list[PageText]
    processed_at: str


class ExtractionSummary(BaseModel):
    """Structured summary of text and table extraction across a PDF."""

    pages_inspected: int = 0
    pages_with_text: int = 0
    empty_text_pages: int = 0
    potentially_scanned_pages: int = 0
    pages_with_tables: int = 0
    pages_without_tables: int = 0
    pages_with_table_errors: int = 0
    total_tables_found: int = 0
    warnings: list[str] = Field(default_factory=list)


class DocumentUploadResponse(BaseModel):
    """Response returned after uploading and processing a DPR PDF."""

    id: str
    project_id: str | None = None
    owner_user_id: str | None = None
    original_filename: str
    document_type: DocumentType
    file_size_bytes: int
    page_count: int
    total_characters: int
    table_count: int
    status: DocumentStatus
    extraction_summary: ExtractionSummary
    uploaded_at: datetime
    processed_at: datetime | None = None


class DocumentListItem(BaseModel):
    """Summary row for the document library."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str | None = None
    owner_user_id: str | None = None
    original_filename: str
    document_type: str
    file_size_bytes: int
    mime_type: str
    page_count: int
    total_characters: int
    table_count: int
    warning_count: int
    status: str
    extraction_method: str
    error_message: str | None = None
    uploaded_at: datetime
    processed_at: datetime | None = None


class DocumentListResponse(BaseModel):
    """Paginated list of documents."""

    items: list[DocumentListItem]
    total_records: int
    page: int
    page_size: int
    total_pages: int


class DocumentDetailResponse(BaseModel):
    """Detailed metadata and extraction summary for a single document."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str | None = None
    owner_user_id: str | None = None
    original_filename: str
    document_type: str
    file_size_bytes: int
    mime_type: str
    page_count: int
    total_characters: int
    table_count: int
    warning_count: int
    status: str
    extraction_method: str
    extraction_summary: ExtractionSummary | None = None
    error_message: str | None = None
    uploaded_at: datetime
    processed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class DocumentStatusResponse(BaseModel):
    """Processing status and counts for a document."""

    document_id: str
    status: str
    extraction_summary: ExtractionSummary | None = None
    page_count: int
    extracted_page_count: int
    table_count: int
    warning_count: int
    error_message: str | None = None


class DocumentDeleteResponse(BaseModel):
    """Result of deleting a document and its stored file."""

    document_id: str
    deleted: bool
    storage_deleted: bool
    message: str
