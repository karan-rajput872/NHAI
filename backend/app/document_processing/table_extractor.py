"""PDF table extraction using pdfplumber with bounding boxes and conservative borderless fallback."""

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
    bbox: list[float] | None = None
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


def _is_plausible_borderless_table(raw_table: list[list[str | None]]) -> bool:
    """Reject ordinary paragraphs misdetected by text-based table strategy."""
    if len(raw_table) < 3:
        return False
    col_count = max((len(r) for r in raw_table), default=0)
    if col_count < 3:
        return False
    total_cells = sum(len(r) for r in raw_table)
    non_empty = sum(1 for r in raw_table for c in r if c and str(c).strip())
    if total_cells == 0 or (non_empty / total_cells) < 0.4:
        return False
    return True


def extract_tables_from_path(pdf_path: Path) -> TableExtractionSummary:
    """Extract detectable tables from every page of a PDF using pdfplumber."""
    summary = TableExtractionSummary()

    with pdfplumber.open(pdf_path) as pdf:
        for page_num, page in enumerate(pdf.pages, start=1):
            summary.pages_inspected += 1
            try:
                method = "pdfplumber"
                if hasattr(page, "find_tables"):
                    found_tables = page.find_tables() or []
                    if not found_tables:
                        # Conservative text-strategy fallback for borderless tables
                        text_tables = page.find_tables(
                            table_settings={
                                "vertical_strategy": "text",
                                "horizontal_strategy": "text",
                                "min_words_vertical": 3,
                                "min_words_horizontal": 2,
                            }
                        ) or []
                        valid_borderless = []
                        for tbl_obj in text_tables:
                            extracted = tbl_obj.extract() or []
                            if _is_plausible_borderless_table(extracted):
                                valid_borderless.append((tbl_obj, extracted))
                        if valid_borderless:
                            found_tables = valid_borderless
                            method = "pdfplumber_borderless"
                            summary.warnings.append(
                                f"Page {page_num}: borderless table(s) detected via text-alignment fallback; verify column boundaries."
                            )
                else:
                    found_tables = [(None, tbl) for tbl in (page.extract_tables() or [])]

                page_table_count = 0
                for item in found_tables:
                    if isinstance(item, tuple):
                        tbl_obj, raw_table = item
                    else:
                        tbl_obj = item
                        raw_table = tbl_obj.extract() or []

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
                    raw_bbox = getattr(tbl_obj, "bbox", None)
                    bbox = [round(float(v), 2) for v in raw_bbox] if raw_bbox and len(raw_bbox) == 4 else None

                    summary.tables.append(
                        ExtractedTableData(
                            page_number=page_num,
                            table_index=page_table_count,
                            row_count=len(raw_rows),
                            column_count=col_count,
                            raw_rows=raw_rows,
                            normalized_rows=normalized_rows,
                            bbox=bbox,
                            extraction_method=method,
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
