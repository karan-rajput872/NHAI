"""Pydantic response and domain schemas for document processing."""

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Health check response payload."""

    status: str = Field(..., examples=["ok"])
    service: str
    version: str
    environment: str
    timestamp: str


class PageText(BaseModel):
    """Extracted text content for a single PDF page."""

    page_number: int = Field(..., ge=1)
    text: str
    char_count: int = Field(..., ge=0)


class DocumentProcessResponse(BaseModel):
    """Structured response from PDF text extraction."""

    document_name: str
    file_size_bytes: int = Field(..., ge=1)
    page_count: int = Field(..., ge=1)
    total_characters: int = Field(..., ge=0)
    pages: list[PageText]
    processed_at: str
