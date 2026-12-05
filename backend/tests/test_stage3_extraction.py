"""Stage 3 tests for deterministic extraction, normalization, provenance, persistence, and APIs."""

from pathlib import Path
from fastapi.testclient import TestClient
import pymupdf
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import create_db_engine, get_db, init_db
from app.extraction.normalizers import normalize_chainage, normalize_dimension, normalize_indian_amount
from app.extraction.table_extractor import extract_entities_from_table
from app.extraction.text_extractor import extract_entities_from_page_text
from app.main import create_app
from tests.auth_helpers import install_test_admin_auth
from app.models.document import DocumentRecord
from app.models.extracted_entity import ExtractedEntityRecord
from app.models.page import DocumentPageRecord


def _build_stage3_synthetic_pdf() -> bytes:
    """Create a synthetic multi-page DPR PDF with text + BOQ + cost tables."""
    doc = pymupdf.open()

    # Page 1: Metadata, Chainage, Geometry, Pavement, Structures, Traffic, Cost
    p1 = doc.new_page()
    lines = [
        "Project Name: Four-Laning of NH-44 Bypass Section",
        "NH Number: NH-44",
        "State: Madhya Pradesh",
        "District: Sagar",
        "Package Number: PKG-IV",
        "Project Length: 24.50 km",
        "Design Speed: 100 km/h",
        "Authority: NHAI",
        "Chainage: 0+000 to 12+500",
        "Survey Point: Ch. 12+500 and Km 1+250",
        "Ordinary math 10+20+30 and count 500 must not be chainage",
        "Carriageway Width: 7.0 m, Shoulder Width: 1.5 m, Right of Way: 45 m",
        "4-Lane Divided Highway",
        "Pavement Crust: GSB 200 mm, WMM 250 mm, DBM 50 mm, BC 40 mm",
        "Ambiguous Layer: DBM - 65",
        "Major Bridge MJB-1 at Ch. 5+250 Span: 3 x 30 m Length: 90 m",
        "Box Culvert at Ch. 8+100 Openings: 2 Width: 4.0 m Height: 3.0 m",
        "Design CBR: 8%, Design Traffic: 45 MSA, AADT: 18,500 vehicles/day",
        "Construction Cost: Rs. 1,25,00,000.50",
        "Grand Total Project Cost: INR 412.75 Crore",
    ]
    y = 40
    for line in lines:
        p1.insert_text((36, y), line, fontsize=8.5)
        y += 18

    # Page 2: BOQ table with bordered grid
    p2 = doc.new_page()
    p2.insert_text((40, 40), "Bill of Quantities (BOQ) Schedule", fontsize=10)
    rows = [
        ["Item No", "Description", "Unit", "Quantity", "Rate", "Amount"],
        ["1.01", "Earthwork Excavation", "cum", "12,500", "250", "31,25,000"],
        ["1.02", "GSB Layer Compacted", "cum", "4,200", "1,100", "46,20,000"],
    ]
    x0, y0 = 36.0, 60.0
    col_w = [55.0, 145.0, 45.0, 75.0, 65.0, 85.0]
    row_h = 24.0
    for r in range(len(rows) + 1):
        p2.draw_line((x0, y0 + r * row_h), (x0 + sum(col_w), y0 + r * row_h))
    cx = x0
    for c in range(len(col_w) + 1):
        p2.draw_line((cx, y0), (cx, y0 + len(rows) * row_h))
        if c < len(col_w):
            cx += col_w[c]
    for ri, row in enumerate(rows):
        cx = x0
        for ci, cell in enumerate(row):
            p2.insert_text((cx + 4, y0 + ri * row_h + 15), cell, fontsize=8)
            cx += col_w[ci]

    data = doc.tobytes()
    doc.close()
    return data


def _create_isolated_client(tmp_path: Path):
    db_path = tmp_path / "stage3_test.db"
    upload_dir = tmp_path / "uploads"
    temp_dir = tmp_path / "tmp"

    engine = create_db_engine(f"sqlite:///{db_path.as_posix()}")
    init_db(engine)
    SessionFactory = sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=Session)

    def override_get_db():
        db = SessionFactory()
        try:
            yield db
        finally:
            db.close()

    def override_get_settings():
        return Settings(
            database_url=f"sqlite:///{db_path.as_posix()}",
            upload_storage_dir=str(upload_dir),
            temp_upload_dir=str(temp_dir),
            max_upload_size_mb=5,
        )

    app = create_app()
    install_test_admin_auth(app)
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = override_get_settings
    client = TestClient(app)
    return client, engine, SessionFactory


def test_normalizers_chainage_units_and_indian_amounts() -> None:
    assert normalize_chainage("0+000") == (0, "metres")
    assert normalize_chainage("12+500") == (12500, "metres")
    assert normalize_chainage("125+500") == (125500, "metres")
    assert normalize_chainage("12+50") is None
    assert normalize_chainage("12+5000") is None
    assert normalize_chainage("500") is None

    assert normalize_dimension("50", "mm", domain="pavement") == ("50", "millimetres", "extracted")
    assert normalize_dimension("1.5", "m", domain="pavement") == ("1500", "millimetres", "extracted")
    assert normalize_dimension("1.5", "m", domain="geometry") == ("1.5", "metres", "extracted")
    assert normalize_dimension("65", None, domain="pavement") == (None, None, "ambiguous")

    assert normalize_indian_amount("Rs. 1,25,00,000.50") == ("12500000.5", "INR")
    assert normalize_indian_amount("INR 412.75 Crore") == ("412.75", "INR_crore")


def test_text_extractor_chainage_pavement_structures_and_cost() -> None:
    text_block = (
        "Chainage: 0+000 to 12+500\n"
        "Values 10+20+30 and 500 are not chainages.\n"
        "GSB 200 mm, WMM 250 mm, DBM 50 mm, BC 40 mm\n"
        "DBM - 65\n"
        "Major Bridge at Ch. 5+250 Span: 3 x 30 m\n"
        "Culvert at Ch. 8+100 Width: 4.0 m\n"
        "Grand Total Project Cost: Rs. 1,25,00,000.50\n"
    )
    items = extract_entities_from_page_text(page_number=1, text=text_block)

    chainages = [e for e in items if e.entity_type == "chainage"]
    assert any(e.entity_subtype == "chainage_range" and e.normalized_value == "0-12500" for e in chainages)
    assert not any(e.raw_value in {"10+20", "20+30", "500"} for e in chainages)

    pavs = [e for e in items if e.entity_type == "pavement_design"]
    assert any(e.field_name == "dbm_thickness" and e.normalized_value == "50" and e.normalized_unit == "millimetres" for e in pavs)
    assert any(e.field_name == "dbm_thickness" and e.extraction_status == "ambiguous" for e in pavs)

    structs = [e for e in items if e.entity_type == "structure"]
    assert len(structs) == 2
    assert any(e.entity_subtype == "major_bridge" and e.attributes.get("span") == "3 x 30 m" for e in structs)

    costs = [e for e in items if e.entity_type == "cost_estimate"]
    assert any(e.entity_subtype == "grand_total" and e.normalized_value == "12500000.5" for e in costs)


def test_table_extractor_boq_with_ragged_rows_and_provenance() -> None:
    table_data = {
        "raw_rows": [
            ["Item No", "Description", "Unit", "Quantity", "Rate", "Amount"],
            ["1.01", "Earthwork Excavation", "cum", "12,500", "250", "31,25,000"],
            ["1.02", "Incomplete Ragged Row", "nos", "10"],  # shorter ragged row
        ]
    }
    items = extract_entities_from_table(table_id="tbl-1", page_number=3, table_data=table_data)
    assert len(items) == 2
    assert items[0].source_table_id == "tbl-1"
    assert items[0].source_row_index == 1
    assert items[0].page_number == 3
    assert items[0].attributes["rate"] == "250"
    assert items[0].attributes["amount"] == "31,25,000"
    assert items[1].source_row_index == 2
    assert items[1].attributes["quantity"] == "10"


def test_stage3_api_lifecycle_idempotency_filtering_and_cascade(tmp_path: Path) -> None:
    client, engine, SessionFactory = _create_isolated_client(tmp_path)
    try:
        pdf_bytes = _build_stage3_synthetic_pdf()
        up_res = client.post(
            "/api/v1/documents",
            files={"file": ("nh44_dpr.pdf", pdf_bytes, "application/pdf")},
            data={"document_type": "report"},
        )
        assert up_res.status_code == 201
        doc_id = up_res.json()["id"]

        # 1. Run extraction
        ext1 = client.post(f"/api/v1/documents/{doc_id}/extract")
        assert ext1.status_code == 200
        run1 = ext1.json()
        assert run1["document_id"] == doc_id
        assert run1["total_entities_extracted"] > 10
        assert "chainage" in run1["counts_by_type"]
        assert "pavement_design" in run1["counts_by_type"]
        assert "structure" in run1["counts_by_type"]
        assert "boq_schedule" in run1["counts_by_type"]
        assert "cost_estimate" in run1["counts_by_type"]
        assert "traffic_survey" in run1["counts_by_type"]

        # 2. Idempotent re-extraction must not duplicate entities
        ext2 = client.post(f"/api/v1/documents/{doc_id}/extract")
        assert ext2.status_code == 200
        assert ext2.json()["total_entities_extracted"] == run1["total_entities_extracted"]

        # 3. Verify persistence across recreated client / separate DB session
        engine.dispose()
        client2, engine2, SessionFactory2 = _create_isolated_client(tmp_path)
        try:
            list_res = client2.get(
                f"/api/v1/documents/{doc_id}/extraction?entity_type=boq_schedule&page=1&page_size=5"
            )
            assert list_res.status_code == 200
            boq_data = list_res.json()
            assert boq_data["total_records"] >= 2
            first_boq = boq_data["items"][0]
            assert first_boq["document_id"] == doc_id
            assert first_boq["page_number"] == 2
            assert first_boq["source_table_id"] is not None
            assert first_boq["source_row_index"] >= 1
            assert 0.0 < first_boq["confidence"] < 1.0

            # Single entity endpoint
            ent_res = client2.get(f"/api/v1/documents/{doc_id}/extraction/{first_boq['id']}")
            assert ent_res.status_code == 200
            assert ent_res.json()["id"] == first_boq["id"]

            # Summary endpoint
            sum_res = client2.get(f"/api/v1/documents/{doc_id}/extraction/summary")
            assert sum_res.status_code == 200
            assert sum_res.json()["total_entities"] == run1["total_entities_extracted"]

            # Delete parent document cascades to extracted_entities
            del_res = client2.delete(f"/api/v1/documents/{doc_id}")
            assert del_res.status_code == 200
            with SessionFactory2() as db:
                rem = db.execute(text("SELECT COUNT(*) FROM extracted_entities")).scalar_one()
                assert rem == 0
        finally:
            engine2.dispose()
    finally:
        engine.dispose()


def test_stage3_missing_empty_needs_ocr_and_rollback_safety(tmp_path: Path, monkeypatch) -> None:
    client, engine, SessionFactory = _create_isolated_client(tmp_path)
    try:
        # Missing document -> 404, invalid UUID -> 400
        assert client.post("/api/v1/documents/not-a-uuid/extract").status_code == 400
        assert client.post("/api/v1/documents/00000000-0000-0000-0000-000000000000/extract").status_code == 404

        # Blank-text document -> not_found
        blank_doc = pymupdf.open()
        blank_doc.new_page()
        blank_bytes = blank_doc.tobytes()
        blank_doc.close()

        up_blank = client.post(
            "/api/v1/documents",
            files={"file": ("blank.pdf", blank_bytes, "application/pdf")},
        )
        blank_id = up_blank.json()["id"]
        ext_blank = client.post(f"/api/v1/documents/{blank_id}/extract")
        assert ext_blank.status_code == 200
        assert ext_blank.json()["overall_status"] == "not_found"

        # Needs-OCR document -> needs_ocr
        with SessionFactory() as db:
            ocr_doc_id = "33333333-3333-3333-3333-333333333333"
            db.add(
                DocumentRecord(
                    id=ocr_doc_id,
                    original_filename="scanned.pdf",
                    storage_filename=f"{ocr_doc_id}.pdf",
                    document_type="drawing",
                    file_size_bytes=100,
                    mime_type="application/pdf",
                    page_count=1,
                    status="completed_with_warnings",
                )
            )
            db.add(
                DocumentPageRecord(
                    document_id=ocr_doc_id,
                    page_number=1,
                    extracted_text="",
                    char_count=0,
                    is_empty_text=True,
                    needs_ocr=True,
                    extraction_status="empty",
                )
            )
            db.commit()

        ext_ocr = client.post(f"/api/v1/documents/{ocr_doc_id}/extract")
        assert ext_ocr.status_code == 200
        assert ext_ocr.json()["overall_status"] == "needs_ocr"
        assert ext_ocr.json()["pages_needing_ocr"] == 1

        # Failed re-extraction preserves previous successful entities
        pdf_bytes = _build_stage3_synthetic_pdf()
        doc_id = client.post(
            "/api/v1/documents",
            files={"file": ("keep_prev.pdf", pdf_bytes, "application/pdf")},
        ).json()["id"]
        first_count = client.post(f"/api/v1/documents/{doc_id}/extract").json()["total_entities_extracted"]
        assert first_count > 0

        def fail_commit(_self):
            raise SQLAlchemyError("Simulated DB commit failure")

        monkeypatch.setattr(Session, "commit", fail_commit)
        fail_res = client.post(f"/api/v1/documents/{doc_id}/extract")
        assert fail_res.status_code == 500
        monkeypatch.undo()

        # Previous entities are still intact!
        sum_after = client.get(f"/api/v1/documents/{doc_id}/extraction/summary")
        assert sum_after.status_code == 200
        assert sum_after.json()["total_entities"] == first_count
    finally:
        engine.dispose()
