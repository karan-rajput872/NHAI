"""Phase D7 end-to-end integration and additive database migration tests."""

import io
from pathlib import Path
from docx import Document as DocxDocument
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from PIL import Image, ImageDraw
import pymupdf
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import create_db_engine, get_db, init_db
from app.document_processing import ocr_engine as ocr_module
from app.main import create_app
from tests.auth_helpers import install_test_admin_auth
from app.models.page import DocumentPageRecord
from app.models.project import ProjectRecord


def _draw_bordered_table(
    page: pymupdf.Page,
    x0: float,
    y0: float,
    col_widths: list[float],
    row_h: float,
    rows: list[list[str]],
) -> None:
    total_w = sum(col_widths)
    num_rows = len(rows)
    for r in range(num_rows + 1):
        y = y0 + r * row_h
        page.draw_line((x0, y), (x0 + total_w, y))
    cur_x = x0
    page.draw_line((cur_x, y0), (cur_x, y0 + num_rows * row_h))
    for w in col_widths:
        cur_x += w
        page.draw_line((cur_x, y0), (cur_x, y0 + num_rows * row_h))

    for r_idx, row in enumerate(rows):
        cur_x = x0
        for c_idx, cell in enumerate(row):
            page.insert_text((cur_x + 4, y0 + r_idx * row_h + 15), cell, fontsize=8.5)
            cur_x += col_widths[c_idx]


def _build_realistic_dpr_pdf() -> bytes:
    doc = pymupdf.open()

    # Page 1: 2-column layout + repeated running header/footer + split-line dimension
    p1 = doc.new_page(width=595, height=842)
    p1.insert_text((50, 28), "NHAI DETAILED PROJECT REPORT - NH-44", fontsize=9)
    p1.insert_text((50, 815), "Page 1 of 4", fontsize=9)
    # Left column
    p1.insert_text((50, 100), "Project Chainage: Km 10+000 to Km 35+000", fontsize=10)
    p1.insert_text((50, 120), "Total Design Length: 25.0 km", fontsize=10)
    p1.insert_text((50, 145), "Carriageway Width:", fontsize=10)
    p1.insert_text((50, 160), "7.0 m (2-lane with paved shoulders)", fontsize=10)
    # Right column
    p1.insert_text((320, 100), "Design Speed: 100 km/h", fontsize=10)
    p1.insert_text((320, 120), "DBM Thickness: 50 mm", fontsize=10)
    p1.insert_text((320, 140), "BC Thickness: 40 mm", fontsize=10)

    # Page 2: Running header/footer + BOQ table part 1
    p2 = doc.new_page(width=595, height=842)
    p2.insert_text((50, 28), "NHAI DETAILED PROJECT REPORT - NH-44", fontsize=9)
    p2.insert_text((50, 815), "Page 2 of 4", fontsize=9)
    p2.insert_text((50, 70), "BILL OF QUANTITIES (PART A)", fontsize=11)
    _draw_bordered_table(
        p2,
        45.0,
        95.0,
        [45.0, 185.0, 55.0, 70.0, 70.0, 85.0],
        24.0,
        [
            ["Item", "Description", "Unit", "Quantity", "Rate", "Amount"],
            ["1.01", "Dense Bituminous Macadam (DBM)", "Cum", "100", "5000", "500000"],
            ["1.02", "Bituminous Concrete (BC)", "Cum", "50", "6000", "300000"],
        ],
    )

    # Page 3: Running header/footer + BOQ table continuation (repeated header) + Cost Schedule
    p3 = doc.new_page(width=595, height=842)
    p3.insert_text((50, 28), "NHAI DETAILED PROJECT REPORT - NH-44", fontsize=9)
    p3.insert_text((50, 815), "Page 3 of 4", fontsize=9)
    _draw_bordered_table(
        p3,
        45.0,
        70.0,
        [45.0, 185.0, 55.0, 70.0, 70.0, 85.0],
        24.0,
        [
            ["Item", "Description", "Unit", "Quantity", "Rate", "Amount"],
            ["1.03", "Granular Sub-Base (GSB)", "Cum", "200", "1500", "300000"],
        ],
    )
    p3.insert_text((50, 210), "ABSTRACT OF PROJECT COST", fontsize=11)
    _draw_bordered_table(
        p3,
        45.0,
        230.0,
        [260.0, 140.0],
        24.0,
        [
            ["Cost Head", "Amount (INR Crore)"],
            ["Civil Construction Cost", "125.50"],
            ["Total Project Cost", "150.00"],
        ],
    )

    # Page 4: Mixed digital + embedded scanned image region
    p4 = doc.new_page(width=595, height=842)
    p4.insert_text((50, 28), "NHAI DETAILED PROJECT REPORT - NH-44", fontsize=9)
    p4.insert_text((50, 815), "Page 4 of 4", fontsize=9)
    p4.insert_text((50, 80), "Section 4.2 Bridge Inventory Summary (Digital Text)", fontsize=10)
    img = Image.new("RGB", (450, 200), "white")
    draw = ImageDraw.Draw(img)
    draw.rectangle((4, 4, 445, 195), outline="black", width=2)
    draw.text((15, 25), "Scanned Appendix: ROW Width 60 m", fill="black")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    p4.insert_image(pymupdf.Rect(50, 130, 500, 330), stream=buf.getvalue())

    data = doc.tobytes()
    doc.close()
    return data


def _create_isolated_client(tmp_path: Path):
    db_path = tmp_path / "phase_d_e2e.db"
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
    return TestClient(app), engine, SessionFactory


def test_phase_d_full_dpr_lifecycle_e2e(tmp_path: Path, monkeypatch) -> None:
    # Mock OCR region extraction so mixed digital/scanned page is exercised deterministically
    monkeypatch.setattr(
        ocr_module.TesseractOcrEngine,
        "check_availability",
        lambda self: ocr_module.OcrAvailability(available=True),
    )
    monkeypatch.setattr(
        ocr_module.TesseractOcrEngine,
        "ocr_region",
        lambda self, page, bbox: ocr_module.OcrPageResult(
            status="completed",
            text="Carriageway Width: 10.5 m",
            char_count=25,
            mean_confidence=0.55,
            language_used="eng",
            extraction_method="tesseract_mock",
            error_message=None,
        ),
    )

    client, engine, SessionFactory = _create_isolated_client(tmp_path)
    try:
        # 1. Create Project
        proj_res = client.post(
            "/api/v1/projects",
            json={"name": "NH-44 Phase D E2E", "highway_number": "NH-44", "description": "E2E test project"},
        )
        assert proj_res.status_code == 201
        project_id = proj_res.json()["id"]

        # 2. Upload realistic multi-page DPR PDF
        pdf_bytes = _build_realistic_dpr_pdf()
        up_res = client.post(
            "/api/v1/documents",
            files={"file": ("NH44_Realistic_DPR.pdf", pdf_bytes, "application/pdf")},
            data={"document_type": "report", "project_id": project_id},
        )
        assert up_res.status_code == 201
        doc_payload = up_res.json()
        doc_id = doc_payload["id"]
        assert doc_payload["page_count"] == 4
        assert doc_payload["status"] in {"uploaded", "completed"}
        if doc_payload["status"] != "completed":
            proc_res = client.post(f"/api/v1/documents/{doc_id}/process")
            assert proc_res.status_code == 200

        # Verify layout_metadata persisted on pages
        with SessionFactory() as db:
            pages = (
                db.query(DocumentPageRecord)
                .filter(DocumentPageRecord.document_id == doc_id)
                .order_by(DocumentPageRecord.page_number)
                .all()
            )
            assert len(pages) == 4
            assert pages[0].layout_metadata is not None
            assert pages[0].layout_metadata.get("is_two_column") is True
            assert pages[3].layout_metadata is not None
            assert len(pages[3].layout_metadata.get("ocr_regions") or []) >= 1

        # 3. Extract entities (Stage 3 + Phase D table stitching + split-line + OCR provenance)
        ext_res = client.post(f"/api/v1/documents/{doc_id}/extract")
        assert ext_res.status_code == 200
        list_ext = client.get(f"/api/v1/documents/{doc_id}/extraction?page_size=100")
        assert list_ext.status_code == 200
        ext_data = list_ext.json()
        assert ext_data["total_records"] >= 8
        items = ext_data["items"]

        # Check 2-column + split-line geometry & pavement entities
        field_names = {e["field_name"] for e in items}
        assert "carriageway_width" in field_names
        assert "design_speed" in field_names
        assert "chainage_range" in field_names
        assert "dbm_thickness" in field_names
        assert "bc_thickness" in field_names

        # Check multi-page BOQ stitching (3 BOQ rows across pages 2 & 3 share logical_table_id)
        boq_items = [e for e in items if e["entity_type"] == "boq_schedule" and e["field_name"] == "boq_item"]
        assert len(boq_items) == 3
        logical_ids = {((e.get("attributes") or {}).get("logical_table_id")) for e in boq_items}
        assert len(logical_ids) == 1 and None not in logical_ids
        assert {e["page_number"] for e in boq_items} == {2, 3}

        # Check OCR region provenance
        ocr_entities = [e for e in items if (e.get("attributes") or {}).get("ocr_derived")]
        assert len(ocr_entities) >= 1
        assert all(e["confidence"] <= 0.65 for e in ocr_entities)

        # 4. Run validation
        val_res = client.post(f"/api/v1/documents/{doc_id}/validate", json={})
        assert val_res.status_code == 200
        assert val_res.json()["total_rules_executed"] >= 5

        # 5. Generate observations
        obs_res = client.post(f"/api/v1/documents/{doc_id}/observations/generate")
        assert obs_res.status_code == 200

        # 6. Export PDF, DOCX, and XLSX reports
        pdf_rep = client.get(f"/api/v1/documents/{doc_id}/reports/pdf")
        assert pdf_rep.status_code == 200
        rep_pdf_doc = pymupdf.open(stream=pdf_rep.content, filetype="pdf")
        assert rep_pdf_doc.page_count >= 2
        rep_pdf_doc.close()

        docx_rep = client.get(f"/api/v1/documents/{doc_id}/reports/docx")
        assert docx_rep.status_code == 200
        docx_doc = DocxDocument(io.BytesIO(docx_rep.content))
        assert len(docx_doc.paragraphs) > 0

        xlsx_rep = client.get(f"/api/v1/documents/{doc_id}/reports/excel")
        assert xlsx_rep.status_code == 200
        wb = load_workbook(io.BytesIO(xlsx_rep.content), data_only=False)
        assert wb.sheetnames == ["Summary", "Validation_Results", "Observations", "Evidence_Register"]
    finally:
        engine.dispose()


def test_pre_phase_d_sqlite_additive_migration_preserves_existing_data(tmp_path: Path) -> None:
    db_path = tmp_path / "legacy_pre_phase_d.db"
    engine = create_db_engine(f"sqlite:///{db_path.as_posix()}")

    # Create pre-Phase-D schema WITHOUT layout_metadata on document_pages
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE projects (
                    id VARCHAR(36) PRIMARY KEY,
                    name VARCHAR(200) NOT NULL,
                    description TEXT,
                    location VARCHAR(200),
                    highway_number VARCHAR(64),
                    project_metadata JSON,
                    created_at DATETIME NOT NULL,
                    updated_at DATETIME NOT NULL
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE documents (
                    id VARCHAR(36) PRIMARY KEY,
                    project_id VARCHAR(36),
                    original_filename VARCHAR(255) NOT NULL,
                    storage_filename VARCHAR(255) NOT NULL,
                    document_type VARCHAR(100) NOT NULL,
                    file_size_bytes INTEGER NOT NULL,
                    mime_type VARCHAR(100) NOT NULL,
                    page_count INTEGER NOT NULL,
                    table_count INTEGER NOT NULL,
                    status VARCHAR(50) NOT NULL,
                    upload_timestamp DATETIME NOT NULL,
                    created_at DATETIME NOT NULL
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE document_pages (
                    id VARCHAR(36) PRIMARY KEY,
                    document_id VARCHAR(36) NOT NULL,
                    page_number INTEGER NOT NULL,
                    extracted_text TEXT NOT NULL,
                    char_count INTEGER NOT NULL,
                    is_empty_text BOOLEAN NOT NULL,
                    needs_ocr BOOLEAN NOT NULL,
                    extraction_status VARCHAR(32) NOT NULL,
                    extraction_method VARCHAR(64) NOT NULL,
                    extracted_at DATETIME NOT NULL,
                    error_message TEXT
                )
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO projects (id, name, description, location, highway_number, project_metadata, created_at, updated_at)
                VALUES ('proj-legacy', 'Legacy Highway', 'Pre-Phase-D', 'Delhi', 'NH-44', '{}', '2026-01-01 00:00:00', '2026-01-01 00:00:00')
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO documents (id, project_id, original_filename, storage_filename, document_type, file_size_bytes, mime_type, page_count, table_count, status, upload_timestamp, created_at)
                VALUES ('doc-legacy', 'proj-legacy', 'legacy.pdf', 'doc-legacy.pdf', 'dpr', 1000, 'application/pdf', 1, 0, 'completed', '2026-01-01 00:00:00', '2026-01-01 00:00:00')
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO document_pages (id, document_id, page_number, extracted_text, char_count, is_empty_text, needs_ocr, extraction_status, extraction_method, extracted_at, error_message)
                VALUES ('page-legacy', 'doc-legacy', 1, 'Legacy page text', 16, 0, 0, 'completed', 'pymupdf', '2026-01-01 00:00:00', NULL)
                """
            )
        )

    try:
        # Run init_db twice to verify idempotency and additive migration
        init_db(engine)
        init_db(engine)

        cols = {c["name"] for c in inspect(engine).get_columns("document_pages")}
        assert "layout_metadata" in cols

        with Session(engine) as db:
            proj = db.get(ProjectRecord, "proj-legacy")
            page = db.get(DocumentPageRecord, "page-legacy")
            assert proj is not None and proj.name == "Legacy Highway"
            assert page is not None and page.extracted_text == "Legacy page text"
            assert page.layout_metadata is None
    finally:
        engine.dispose()
