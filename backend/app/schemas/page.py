"""Pydantic schemas for document page metadata and page text retrieval."""

from datetime import datetime
from pydantic import BaseModel, ConfigDict


class PageSummary(BaseModel):
    """Page-level metadata without full text payload."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    page_number: int
    char_count: int
    is_empty_text: bool
    needs_ocr: bool
    extraction_status: str
    extraction_method: str
    extracted_at: datetime
    error_message: str | None = None


class PageListResponse(BaseModel):
    """Paginated list of page summaries for a document."""

    document_id: str
    original_filename: str
    items: list[PageSummary]
    total_records: int
    page: int
    page_size: int
    total_pages: int


class PageDetailResponse(BaseModel):
    """Individual page extracted text and metadata."""

    document_id: str
    original_filename: str
    page_number: int
    extracted_text: str
    char_count: int
    is_empty_text: bool
    needs_ocr: bool
    extraction_method: str
    extraction_status: str
    extracted_at: datetime
    error_message: str | None = None
