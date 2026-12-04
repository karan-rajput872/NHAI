"""Gate D3 tests: multi-page table stitching, captions, merged cells, borderless & hybrid tables."""

from pathlib import Path
import pymupdf

from app.document_processing.table_extractor import extract_tables_from_path
from app.extraction.table_extractor import (
    TableRecordInput,
    extract_entities_from_table,
    extract_entities_from_tables,
)


def test_multipage_boq_with_repeated_headers_and_headerless_continuation() -> None:
    """3-page BOQ (repeated header on p2, headerless continuation on p3) stitches with exact row provenance."""
    tables = [
        TableRecordInput(
            id="tbl-p1",
            page_number=1,
            column_count=6,
            table_data={
                "raw_rows": [
                    ["Table 4.1: Bill of Quantities", None, None, None, None, None],
                    ["Item No", "Description", "Unit", "Quantity", "Rate", "Amount"],
                    ["1.01", "Clearing and Grubbing", "Ha", "10", "5000", "50000"],
                ]
            },
        ),
        TableRecordInput(
            id="tbl-p2",
            page_number=2,
            column_count=6,
            table_data={
                "raw_rows": [
                    ["Item No", "Description", "Unit", "Quantity", "Rate", "Amount"],
                    ["1.02", "Earthwork Excavation", "cum", "2000", "250", "500000"],
                ]
            },
        ),
        TableRecordInput(
            id="tbl-p3",
            page_number=3,
            column_count=6,
            table_data={
                "raw_rows": [
                    ["1.03", "GSB Granular Sub-base", "cum", "1500", "1200", "1800000"],
                ]
            },
        ),
    ]
    entities = extract_entities_from_tables(tables)
    assert len(entities) == 3
    assert [e.page_number for e in entities] == [1, 2, 3]
    assert [e.source_table_id for e in entities] == ["tbl-p1", "tbl-p2", "tbl-p3"]
    assert all(e.attributes["logical_table_id"] == "tbl-p1" for e in entities)
    # Repeated header must not become a BOQ entity
    assert all(e.raw_value != "Description" for e in entities)


def test_unrelated_consecutive_tables_not_merged_and_hybrid_table_supported() -> None:
    """Unrelated tables on consecutive pages stay separate; hybrid BOQ+Cost tables extract both."""
    tables = [
        TableRecordInput(
            id="tbl-boq",
            page_number=1,
            column_count=6,
            table_data={
                "raw_rows": [
                    ["Item No", "Description", "Unit", "Quantity", "Rate", "Amount (Crore)"],
                    ["1.01", "Civil Construction Cost", "LS", "1", "120.0", "120.0"],
                ]
            },
        ),
        TableRecordInput(
            id="tbl-struct",
            page_number=2,
            column_count=4,
            table_data={
                "raw_rows": [
                    ["ID", "Structure Type", "Chainage", "Span"],
                    ["MJB-1", "Major Bridge", "12+500", "3 x 30 m"],
                ]
            },
        ),
    ]
    entities = extract_entities_from_tables(tables)
    types = {e.entity_type for e in entities}
    assert {"boq_schedule", "cost_estimate", "structure"}.issubset(types)
    struct_ent = next(e for e in entities if e.entity_type == "structure")
    assert struct_ent.attributes["logical_table_id"] == "tbl-struct"


def test_merged_cells_and_multirow_headers_and_borderless_pdf(tmp_path: Path) -> None:
    """Merged cells forward-fill safely; multi-row headers merge unit; borderless PDF table detected."""
    rows = [
        ["Layer", "Thickness", "Unit"],
        ["", "(design)", ""],
        ["GSB", "200", "mm"],
        ["WMM", "250", "mm"],
    ]
    pav_ents = extract_entities_from_table("tbl-pav", 2, {"raw_rows": rows})
    assert len(pav_ents) == 2
    assert pav_ents[0].normalized_value == "200"
    assert pav_ents[0].normalized_unit == "millimetres"

    # Borderless table in a real PDF
    pdf_path = tmp_path / "borderless.pdf"
    doc = pymupdf.open()
    page = doc.new_page()
    y = 80
    for r in [
        ("Item No", "Description", "Unit", "Qty", "Rate", "Amount"),
        ("1.01", "Excavation", "cum", "100", "200", "20000"),
        ("1.02", "Embankment", "cum", "300", "150", "45000"),
    ]:
        xs = [50, 110, 240, 300, 360, 430]
        for x, val in zip(xs, r):
            page.insert_text((x, y), val, fontsize=10)
        y += 22
    doc.save(pdf_path)
    doc.close()

    summary = extract_tables_from_path(pdf_path)
    assert len(summary.tables) >= 1
    assert summary.tables[0].extraction_method == "pdfplumber_borderless"
    assert summary.tables[0].bbox is not None
