"""PDF table extraction using pdfplumber."""

from dataclasses import dataclass, field
from pathlib import Path
import pdfplumber


@dataclass
class ExtractedTableData:
    """Structured table extracted from a single PDF page."""

    page_number: int
    table_index: int
    row_count: int
    column_count: int
    raw_rows: list[list[str | None]]
    normalized_rows: list[list[str]]
    extraction_status: str = "completed"
    extraction_method: str = "pdfplumber"
    error_message: str | None = None


@dataclass
class TableExtractionSummary:
    """Aggregate table extraction results and per-page diagnostics."""

    tables: list[ExtractedTableData] = field(default_factory=list)
    pages_inspected: int = 0
    pages_with_tables: int = 0
    pages_without_tables: int = 0
    pages_with_errors: int = 0
    warnings: list[str] = field(default_factory=list)


def _normalize_cell(cell: str | None) -> str:
    """Normalize whitespace in a cell without altering units, numbers, or chainage."""
    if cell is None:
        return ""
    return " ".join(str(cell).split())


def extract_tables_from_path(pdf_path: Path) -> TableExtractionSummary:
    """Extract detectable tables from every page of a PDF using pdfplumber."""
    summary = TableExtractionSummary()

    with pdfplumber.open(pdf_path) as pdf:
        for page_num, page in enumerate(pdf.pages, start=1):
            summary.pages_inspected += 1
            try:
                raw_tables = page.extract_tables() or []
                page_table_count = 0

                for raw_table in raw_tables:
                    if not raw_table:
                        continue
                    col_count = max((len(row) for row in raw_table), default=0)
                    if col_count == 0:
                        continue

                    page_table_count += 1
                    raw_rows: list[list[str | None]] = [
                        [cell if cell is None else str(cell) for cell in row]
                        for row in raw_table
                    ]
                    normalized_rows: list[list[str]] = [
                        [_normalize_cell(cell) for cell in row]
                        for row in raw_table
                    ]

                    summary.tables.append(
                        ExtractedTableData(
                            page_number=page_num,
                            table_index=page_table_count,
                            row_count=len(raw_rows),
                            column_count=col_count,
                            raw_rows=raw_rows,
                            normalized_rows=normalized_rows,
                        )
                    )

                if page_table_count > 0:
                    summary.pages_with_tables += 1
                else:
                    summary.pages_without_tables += 1
            except Exception:
                summary.pages_with_errors += 1
                summary.warnings.append(
                    f"Table extraction encountered an error on page {page_num}."
                )

    return summary
