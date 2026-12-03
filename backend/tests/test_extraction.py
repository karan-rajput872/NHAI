"""Synthetic PDF text and table extraction tests (PyMuPDF + pdfplumber)."""

from pathlib import Path
import pymupdf

from app.document_processing.pdf_processor import extract_pages_from_path
from app.document_processing.table_extractor import (
    _normalize_cell,
    extract_tables_from_path,
)


def _draw_table(
    page: pymupdf.Page,
    x0: float,
    y0: float,
    col_widths: list[float],
    row_height: float,
    rows: list[list[str]],
) -> None:
    """Draw a bordered grid table with text into a PyMuPDF page."""
    num_rows = len(rows)
    num_cols = len(col_widths)
    total_w = sum(col_widths)
    total_h = num_rows * row_height

    for r in range(num_rows + 1):
        y = y0 + r * row_height
        page.draw_line((x0, y), (x0 + total_w, y))

    cur_x = x0
    for c in range(num_cols + 1):
        page.draw_line((cur_x, y0), (cur_x, y0 + total_h))
        if c < num_cols:
            cur_x += col_widths[c]

    for r_idx, row in enumerate(rows):
        cur_x = x0
        for c_idx, cell in enumerate(row):
            if cell:
                page.insert_text(
                    (cur_x + 6, y0 + r_idx * row_height + 16),
                    cell,
                    fontsize=9,
                )
            cur_x += col_widths[c_idx]


def test_text_and_multi_table_extraction(tmp_path: Path) -> None:
    pdf_path = tmp_path / "synthetic_tables.pdf"
    doc = pymupdf.open()

    # Page 1: text-only
    p1 = doc.new_page()
    p1.insert_text((50, 60), "Page 1: Executive Summary for NH-44 Widening")

    # Page 2: two tables + heading text, including empty cell & units
    p2 = doc.new_page()
    p2.insert_text((50, 50), "Page 2: Chainage and BOQ Summary")
    _draw_table(
        p2,
        x0=50,
        y0=80,
        col_widths=[120, 120, 120],
        row_height=26,
        rows=[
            ["Chainage", "Length (km)", "Lane Config"],
            ["0+000 - 12+500", "12.50", "4-Lane"],
            ["12+500 - 25+000", "", "6-Lane"],
        ],
    )
    _draw_table(
        p2,
        x0=50,
        y0=210,
        col_widths=[140, 140],
        row_height=26,
        rows=[
            ["Structure", "Count"],
            ["Major Bridge", "2"],
        ],
    )

    # Page 3: table on another page
    p3 = doc.new_page()
    _draw_table(
        p3,
        x0=50,
        y0=80,
        col_widths=[150, 150],
        row_height=26,
        rows=[
            ["Cost Head", "INR Crore"],
            ["Civil Works", "412.750"],
        ],
    )

    # Page 4: blank page (no text, no tables)
    doc.new_page()

    doc.save(pdf_path)
    doc.close()

    pages = extract_pages_from_path(pdf_path, "synthetic_tables.pdf")
    assert len(pages) == 4
    assert pages[0].page_number == 1
    assert "NH-44 Widening" in pages[0].extracted_text
    assert pages[3].page_number == 4
    assert pages[3].is_empty_text is True
    assert pages[3].extraction_status == "empty"

    table_summary = extract_tables_from_path(pdf_path)
    assert table_summary.pages_inspected == 4
    assert table_summary.pages_with_tables == 2
    assert table_summary.pages_without_tables == 2
    assert table_summary.pages_with_errors == 0
    assert len(table_summary.tables) == 3

    t1, t2, t3 = table_summary.tables
    assert (t1.page_number, t1.table_index, t1.row_count, t1.column_count) == (2, 1, 3, 3)
    assert t1.raw_rows[1][0] == "0+000 - 12+500"
    assert t1.raw_rows[1][1] == "12.50"
    assert t1.normalized_rows[2][1] == ""

    assert (t2.page_number, t2.table_index, t2.row_count, t2.column_count) == (2, 2, 2, 2)
    assert (t3.page_number, t3.table_index, t3.row_count, t3.column_count) == (3, 1, 2, 2)
    assert t3.raw_rows[1][1] == "412.750"
    assert t3.normalized_rows[1][1] == "412.750"


def test_inconsistent_row_lengths_and_unit_preservation(tmp_path: Path, monkeypatch) -> None:
    pdf_path = tmp_path / "ragged.pdf"
    doc = pymupdf.open()
    doc.new_page().insert_text((50, 50), "Ragged table test")
    doc.save(pdf_path)
    doc.close()

    class FakePage:
        def extract_tables(self):
            return [
                [
                    ["Chainage", "Width (m)", "Notes"],
                    ["0+500", "12.50 m"],  # shorter row
                    ["1+000", None, "Culvert  \n  RCC"],
                ]
            ]

    class FakePDF:
        pages = [FakePage()]

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr("pdfplumber.open", lambda _path: FakePDF())
    summary = extract_tables_from_path(pdf_path)
    assert len(summary.tables) == 1
    tbl = summary.tables[0]
    assert tbl.row_count == 3
    assert tbl.column_count == 3
    assert len(tbl.raw_rows[1]) == 2
    assert tbl.normalized_rows[1][1] == "12.50 m"
    assert tbl.normalized_rows[2][2] == "Culvert RCC"
    assert _normalize_cell(None) == ""


def test_per_page_failure_does_not_destroy_other_pages(tmp_path: Path, monkeypatch) -> None:
    pdf_path = tmp_path / "partial_fail.pdf"
    doc = pymupdf.open()
    doc.new_page().insert_text((50, 50), "Valid Page 1 Text")
    doc.new_page().insert_text((50, 50), "Page 2 Text")
    doc.save(pdf_path)
    doc.close()

    original_open = pymupdf.open

    class WrappedPage:
        def __init__(self, page, index: int):
            self._page = page
            self._index = index

        def get_text(self, mode: str):
            if self._index == 1:
                raise RuntimeError("Simulated page 2 decode error")
            return self._page.get_text(mode)

        def get_images(self, full: bool = False):
            return self._page.get_images(full=full)

    class WrappedDoc:
        def __init__(self, real_doc):
            self._doc = real_doc
            self.needs_pass = real_doc.needs_pass
            self.page_count = real_doc.page_count

        def __enter__(self):
            return self

        def __exit__(self, *args):
            self._doc.close()
            return False

        def __iter__(self):
            for idx, p in enumerate(self._doc):
                yield WrappedPage(p, idx)

    monkeypatch.setattr("pymupdf.open", lambda path: WrappedDoc(original_open(path)))
    pages = extract_pages_from_path(pdf_path, "partial_fail.pdf")
    assert len(pages) == 2
    assert pages[0].extraction_status == "completed"
    assert "Valid Page 1 Text" in pages[0].extracted_text
    assert pages[1].extraction_status == "failed"
    assert pages[1].error_message is not None
