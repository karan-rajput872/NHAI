"""Pydantic schemas for extracted PDF tables."""

from datetime import datetime
from pydantic import BaseModel, ConfigDict


class TableDataPayload(BaseModel):
    """Structured table rows preserving raw and whitespace-normalized cells."""

    raw_rows: list[list[str | None]]
    normalized_rows: list[list[str]]


class TableItem(BaseModel):
    """Single extracted table record."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    document_id: str
    page_number: int
    table_index: int
    row_count: int
    column_count: int
    table_data: TableDataPayload
    extraction_method: str
    extraction_status: str
    extracted_at: datetime
    error_message: str | None = None


class TableListResponse(BaseModel):
    """List of extracted tables for a document (optionally filtered by page)."""

    document_id: str
    original_filename: str
    page_number: int | None = None
    total_tables: int
    items: list[TableItem]
