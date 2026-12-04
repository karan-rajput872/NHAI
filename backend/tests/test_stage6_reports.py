"""Stage 6 tests for PDF, DOCX, and Excel engineering review reports."""

import io
from pathlib import Path
from docx import Document as DocxDocument
from fastapi.testclient import TestClient
from openpyxl import load_workbook
import pymupdf
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import create_db_engine, get_db, init_db
from app.main import create_app
from tests.auth_helpers import install_test_admin_auth
from app.models.document import DocumentRecord
from app.models.extracted_entity import ExtractedEntityRecord
from app.models.validation_result import ValidationResultRecord
from app.reports.excel_renderer import sanitize_excel_cell


def _create_isolated_client(tmp_path: Path):
    db_path = tmp_path / "stage6_test.db"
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
    return client, engine, SessionFactory, temp_dir


def _extract_docx_all_text(doc: DocxDocument) -> str:
    parts = [p.text for p in doc.paragraphs]
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                parts.append(cell.text)
    return "\n".join(parts)


def test_excel_formula_injection_sanitization() -> None:
    assert sanitize_excel_cell("=CMD|'/C calc'!A0") == "'=CMD|'/C calc'!A0"
    assert sanitize_excel_cell("+1+1") == "'+1+1"
    assert sanitize_excel_cell("-2+3") == "'-2+3"
    assert sanitize_excel_cell("@SUM(1+1)") == "'@SUM(1+1)"
    assert sanitize_excel_cell(" =HYPERLINK()") == "' =HYPERLINK()"
    assert sanitize_excel_cell(42) == 42
    assert sanitize_excel_cell(0.9) == 0.9


def test_stage6_pdf_docx_excel_full_content_and_immutability(tmp_path: Path) -> None:
    client, engine, SessionFactory, temp_dir = _create_isolated_client(tmp_path)
    try:
        doc1_id = "11111111-1111-1111-1111-111111111111"
        doc2_id = "22222222-2222-2222-2222-222222222222"

        long_text = ("Long engineering alignment specification – ₹ 1,25,000 × 3 ≥ 0. " * 25).strip()
        with SessionFactory() as db:
            db.add(DocumentRecord(id=doc1_id, original_filename="NH44 Report & Vol 1.pdf", storage_filename=f"{doc1_id}.pdf", document_type="report", file_size_bytes=2048, mime_type="application/pdf", page_count=12, table_count=3, status="completed"))
            db.add(DocumentRecord(id=doc2_id, original_filename="NH44 Schedule Vol 2.pdf", storage_filename=f"{doc2_id}.pdf", document_type="schedule", file_size_bytes=1024, mime_type="application/pdf", page_count=5, table_count=2, status="completed"))
            db.add(ExtractedEntityRecord(id="e1", document_id=doc1_id, entity_type="pavement_design", entity_subtype="pavement_layer", field_name="dbm_thickness", raw_value="DBM 50 mm", normalized_value="50", normalized_unit="millimetres", attributes={"layer_name": "DBM"}, page_number=4, source_text=long_text, extraction_method="regex_labeled_text", confidence=0.9))
            db.add(ExtractedEntityRecord(id="e2", document_id=doc2_id, entity_type="pavement_design", entity_subtype="pavement_layer", field_name="dbm_thickness", raw_value="=DBM 75 mm", normalized_value="75", normalized_unit="millimetres", attributes={"layer_name": "DBM"}, page_number=2, source_row_index=5, source_text="=CMD|'/C calc'!A0", extraction_method="table_header_row", confidence=0.88))
            db.add(ValidationResultRecord(id="vr-miss", document_id=doc1_id, rule_id="VAL-BOQ-002", rule_name="BOQ Math", validation_category="boq", validation_status="FAIL", summary="Missing BOQ evidence", explanation="Missing evidence test", expected_value="100", observed_value="90", difference="10", source_entity_ids=[], source_references=[]))
            db.commit()

        assert client.post(f"/api/v1/documents/{doc1_id}/validate", json={"related_document_ids": [doc2_id]}).status_code == 200
        with SessionFactory() as db:
            db.add(ValidationResultRecord(id="vr-miss-2", document_id=doc1_id, rule_id="VAL-BOQ-002", rule_name="BOQ Math", validation_category="boq", validation_status="FAIL", summary="Missing BOQ evidence", explanation="Missing evidence test", expected_value="100", observed_value="90", difference="10", source_entity_ids=[], source_references=[]))
            db.commit()

        assert client.post(f"/api/v1/documents/{doc1_id}/observations/generate").status_code == 200
        obs_list = client.get(f"/api/v1/documents/{doc1_id}/observations?severity=MAJOR").json()["items"]
        maj_id = obs_list[0]["id"]

        assert client.patch(
            f"/api/v1/documents/{doc1_id}/observations/{maj_id}/review",
            json={"target_status": "ACCEPTED", "reviewer_comment": "Checked against IRC pavement table."},
        ).status_code == 200
        assert client.patch(
            f"/api/v1/documents/{doc1_id}/observations/{maj_id}/review",
            json={"target_status": "RESOLVED", "resolution_note": "Corrigendum issued for 75 mm."},
        ).status_code == 200

        # Capture DB counts before report generation to verify strict read-only immutability
        with SessionFactory() as db:
            counts_before = (
                db.execute(text("SELECT COUNT(*) FROM validation_results")).scalar_one(),
                db.execute(text("SELECT COUNT(*) FROM review_observations")).scalar_one(),
                db.execute(text("SELECT COUNT(*) FROM observation_evidences")).scalar_one(),
            )

        # 1. PDF Report
        pdf_res = client.get(f"/api/v1/documents/{doc1_id}/reports/pdf")
        assert pdf_res.status_code == 200
        assert pdf_res.headers["content-type"].startswith("application/pdf")
        assert 'attachment; filename="' in pdf_res.headers["content-disposition"]
        assert pdf_res.headers["content-disposition"].endswith('_review_report.pdf"')

        pdf_doc = pymupdf.open(stream=pdf_res.content, filetype="pdf")
        assert pdf_doc.page_count >= 2
        pdf_text = " ".join(" ".join(p.get_text() for p in pdf_doc).split())
        pdf_doc.close()
        assert "NH44 Report & Vol 1.pdf" in pdf_text
        assert "NH44 Schedule Vol 2.pdf" in pdf_text
        assert "Checked against IRC pavement table." in pdf_text
        assert "Corrigendum issued for 75 mm." in pdf_text
        assert "Page 1 of" in pdf_text

        # 2. DOCX Report
        docx_res = client.get(f"/api/v1/documents/{doc1_id}/reports/docx")
        assert docx_res.status_code == 200
        assert "wordprocessingml.document" in docx_res.headers["content-type"]
        docx_doc = DocxDocument(io.BytesIO(docx_res.content))
        docx_text = _extract_docx_all_text(docx_doc)
        assert "NH44 Report & Vol 1.pdf" in docx_text
        assert "NH44 Schedule Vol 2.pdf" in docx_text
        assert "Corrigendum issued for 75 mm." in docx_text
        assert "No source entity references were recorded" in docx_text

        # 3. Excel Report
        xlsx_res = client.get(f"/api/v1/documents/{doc1_id}/reports/excel")
        assert xlsx_res.status_code == 200
        assert "spreadsheetml.sheet" in xlsx_res.headers["content-type"]
        wb = load_workbook(io.BytesIO(xlsx_res.content), data_only=False)
        assert wb.sheetnames == ["Summary", "Validation_Results", "Observations", "Evidence_Register"]

        ws_sum = wb["Summary"]
        assert ws_sum.freeze_panes == "A2"
        assert ws_sum.auto_filter.ref is not None
        # Numeric page_count preserved as int
        page_row = [r for r in ws_sum.iter_rows(values_only=True) if r[0] == "Page Count"][0]
        assert page_row[1] == 12

        ws_ev = wb["Evidence_Register"]
        ev_values = [cell for row in ws_ev.iter_rows(values_only=True) for cell in row]
        assert "'=DBM 75 mm" in ev_values
        assert "'=CMD|'/C calc'!A0" in ev_values
        wb.close()

        # Verify DB immutability & clean temp_dir
        with SessionFactory() as db:
            counts_after = (
                db.execute(text("SELECT COUNT(*) FROM validation_results")).scalar_one(),
                db.execute(text("SELECT COUNT(*) FROM review_observations")).scalar_one(),
                db.execute(text("SELECT COUNT(*) FROM observation_evidences")).scalar_one(),
            )
        assert counts_before == counts_after
        assert list(temp_dir.glob("*")) == []
    finally:
        engine.dispose()


def test_stage6_filters_empty_reports_and_error_responses(tmp_path: Path) -> None:
    client, engine, SessionFactory, _ = _create_isolated_client(tmp_path)
    try:
        # Invalid UUID -> 400; missing doc -> 404
        assert client.get("/api/v1/documents/not-a-uuid/reports/pdf").status_code == 400
        assert client.get("/api/v1/documents/00000000-0000-0000-0000-000000000000/reports/docx").status_code == 404
        assert client.get("/api/v1/documents/00000000-0000-0000-0000-000000000000/reports/excel").status_code == 404

        empty_doc_id = "55555555-5555-5555-5555-555555555555"
        with SessionFactory() as db:
            db.add(DocumentRecord(id=empty_doc_id, original_filename="empty_obs.pdf", storage_filename=f"{empty_doc_id}.pdf", document_type="other", file_size_bytes=512, mime_type="application/pdf", page_count=1, table_count=0, status="completed"))
            db.commit()

        # Empty document (0 validations, 0 observations) still generates valid PDF/DOCX/Excel
        r_pdf = client.get(f"/api/v1/documents/{empty_doc_id}/reports/pdf")
        assert r_pdf.status_code == 200
        pdf_doc = pymupdf.open(stream=r_pdf.content, filetype="pdf")
        assert "No engineering observations matched" in pdf_doc[0].get_text()
        pdf_doc.close()

        r_docx = client.get(f"/api/v1/documents/{empty_doc_id}/reports/docx")
        assert r_docx.status_code == 200
        assert "No engineering observations matched" in _extract_docx_all_text(DocxDocument(io.BytesIO(r_docx.content)))

        r_xlsx = client.get(
            f"/api/v1/documents/{empty_doc_id}/reports/excel?severity=CRITICAL&observation_status=PENDING_REVIEW&observation_category=pavement"
        )
        assert r_xlsx.status_code == 200
        wb = load_workbook(io.BytesIO(r_xlsx.content))
        assert wb["Observations"].max_row == 1  # header row only
        wb.close()
    finally:
        engine.dispose()
