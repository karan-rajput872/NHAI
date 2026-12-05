"""Phase C final gap-closure audit tests: security, snapshots, migration, provenance, and reports."""

import io
from pathlib import Path
from docx import Document as DocxDocument
from fastapi.testclient import TestClient
from openpyxl import load_workbook
import pymupdf
import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.database import create_db_engine, get_db, init_db
from app.main import create_app
from tests.auth_helpers import install_test_admin_auth


def _build_pdf(text_content: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((60, 72), text_content)
    data = doc.tobytes()
    doc.close()
    return data


def _setup_client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    admin_enabled: bool = False,
    admin_token: str = "",
):
    db_file = tmp_path / "audit_test.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("UPLOAD_STORAGE_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("TEMP_UPLOAD_DIR", str(tmp_path / "tmp"))
    monkeypatch.setenv("OCR_ENABLED", "false")
    monkeypatch.setenv("STANDARDS_ADMIN_VERIFICATION_ENABLED", "true" if admin_enabled else "false")
    monkeypatch.setenv("STANDARDS_ADMIN_TOKEN", admin_token)
    get_settings.cache_clear()

    engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    init_db(engine)
    SessionFactory = sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=Session)

    def override_db():
        db = SessionFactory()
        try:
            yield db
        finally:
            db.close()

    app = create_app()
    install_test_admin_auth(app)
    app.dependency_overrides[get_db] = override_db
    return TestClient(app), engine


def test_admin_gate_edge_cases_and_registration_cannot_self_verify(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Enabling gate with empty token still denies 403, and registration ignores verification_status."""
    client, _ = _setup_client(tmp_path, monkeypatch, admin_enabled=True, admin_token="")
    try:
        reg = client.post(
            "/api/v1/standards",
            json={
                "source_code": "AUDIT-SELF-VERIFY",
                "authority": "SYNTHETIC_TEST_ONLY",
                "document_title": "Synthetic Spec",
                "document_code": "SYN-1",
                "edition": "2026",
                "clause_reference": "Cl. 1",
                "requirement_summary": "Test",
                "source_uri": "https://example.invalid/syn1",
                "verification_status": "VERIFIED",
            },
        )
        assert reg.status_code == 201
        src = reg.json()
        assert src["verification_status"] == "SOURCE_UNVERIFIED"

        # Empty server token must still deny verification even when header is sent
        res = client.post(
            f"/api/v1/standards/{src['id']}/verify",
            headers={"X-Standards-Admin-Token": ""},
            json={"verifier_id": "eng-1", "verification_notes": "Attempt"},
        )
        assert res.status_code == 403
    finally:
        get_settings.cache_clear()


def test_partial_deprecated_and_legacy_citation_behavior_and_snapshot_immutability(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PARTIAL/DEPRECATED block PASS/FAIL; legacy citations stay CALLER_SUPPLIED_UNVERIFIED; snapshots survive edits."""
    client, _ = _setup_client(
        tmp_path, monkeypatch, admin_enabled=True, admin_token="audit-secret-token"
    )
    try:
        s_partial = client.post(
            "/api/v1/standards",
            json={
                "source_code": "AUDIT-PARTIAL",
                "authority": "SYNTHETIC_TEST_ONLY",
                "document_title": "Synthetic Partial Spec",
                "document_code": "SYN-P",
                "edition": "2026",
                "clause_reference": "Cl. 2",
                "requirement_summary": "Partial test spec",
                "source_uri": "https://example.invalid/synp",
            },
        ).json()
        assert (
            client.post(
                f"/api/v1/standards/{s_partial['id']}/verify",
                headers={"X-Standards-Admin-Token": "audit-secret-token"},
                json={
                    "verifier_id": "auditor-1",
                    "verification_notes": "Marked partial",
                    "target_status": "PARTIAL",
                },
            ).status_code
            == 200
        )

        s_ver = client.post(
            "/api/v1/standards",
            json={
                "source_code": "AUDIT-VERIFIED",
                "authority": "SYNTHETIC_TEST_ONLY",
                "document_title": "Synthetic Verified Spec",
                "document_code": "SYN-V",
                "edition": "2026",
                "revision": "Rev-1",
                "clause_reference": "Cl. 3.1",
                "requirement_summary": "Verified test carriageway >= 7.0 m",
                "source_uri": "https://example.invalid/synv",
            },
        ).json()
        assert (
            client.post(
                f"/api/v1/standards/{s_ver['id']}/verify",
                headers={"X-Standards-Admin-Token": "audit-secret-token"},
                json={"verifier_id": "auditor-1", "verification_notes": "Verified fixture"},
            ).status_code
            == 200
        )

        d1 = client.post(
            "/api/v1/documents",
            files={"file": ("audit_doc.pdf", _build_pdf("Carriageway Width: 7.0 m"), "application/pdf")},
            data={"document_type": "report"},
        ).json()["id"]
        assert client.post(f"/api/v1/documents/{d1}/extract").status_code == 200

        # Validate with VERIFIED, PARTIAL, and legacy caller-supplied citation
        v_res = client.post(
            f"/api/v1/documents/{d1}/validate",
            json={
                "explicit_requirements": [
                    {
                        "source_id": s_ver["id"],
                        "standard_name": "Synthetic Verified Spec",
                        "clause_reference": "Cl. 3.1",
                        "requirement_summary": "Min 7.0 m",
                        "target_field": "carriageway_width",
                        "min_value": 7.0,
                        "expected_unit": "m",
                    },
                    {
                        "source_id": s_partial["id"],
                        "standard_name": "Synthetic Partial Spec",
                        "clause_reference": "Cl. 2",
                        "requirement_summary": "Partial blocked",
                        "target_field": "carriageway_width",
                        "min_value": 7.0,
                        "expected_unit": "m",
                    },
                    {
                        "standard_name": "Caller Citation Only",
                        "clause_reference": "Cl. X",
                        "requirement_summary": "Caller-supplied check",
                        "target_field": "carriageway_width",
                        "min_value": 7.0,
                        "expected_unit": "m",
                    },
                ]
            },
        )
        assert v_res.status_code == 200
        items = client.get(
            f"/api/v1/documents/{d1}/validations?validation_category=engineering_requirement"
        ).json()["items"]
        assert len(items) == 3

        ver_item = next(
            i for i in items if i["attributes"]["evaluation_trace"]["source_verification_status"] == "VERIFIED"
        )
        assert ver_item["validation_status"] == "PASS"
        assert ver_item["attributes"]["evaluation_trace"]["source_ids"] == [s_ver["id"]]
        assert ver_item["attributes"]["evaluation_trace"]["source_snapshot"]["revision"] == "Rev-1"

        part_item = next(
            i for i in items if i["attributes"]["evaluation_trace"]["source_verification_status"] == "PARTIAL"
        )
        assert part_item["validation_status"] == "NOT_EVALUATED"

        caller_item = next(
            i
            for i in items
            if i["attributes"]["evaluation_trace"]["source_verification_status"] == "CALLER_SUPPLIED_UNVERIFIED"
        )
        assert caller_item["attributes"]["evaluation_trace"]["evaluation_type"] == "ENGINEERING_REQUIREMENT"

        # Substantively edit s_ver -> resets s_ver to SOURCE_UNVERIFIED, but historical snapshot stays VERIFIED
        patched = client.patch(
            f"/api/v1/standards/{s_ver['id']}",
            json={"requirement_summary": "Edited requirement"},
        ).json()
        assert patched["verification_status"] == "SOURCE_UNVERIFIED"

        hist = client.get(
            f"/api/v1/documents/{d1}/validations?validation_category=engineering_requirement"
        ).json()["items"]
        hist_ver = next(i for i in hist if i["id"] == ver_item["id"])
        assert hist_ver["attributes"]["evaluation_trace"]["source_snapshot"]["verification_status"] == "VERIFIED"

        # Generate PDF/DOCX/XLSX and verify trace content
        pdf_doc = pymupdf.open(stream=client.get(f"/api/v1/documents/{d1}/reports/pdf").content, filetype="pdf")
        pdf_txt = " ".join(" ".join(p.get_text() for p in pdf_doc).split())
        pdf_doc.close()
        assert "Synthetic Verified Spec" in pdf_txt
        assert "VERIFIED" in pdf_txt

        docx_doc = DocxDocument(io.BytesIO(client.get(f"/api/v1/documents/{d1}/reports/docx").content))
        docx_cells = " ".join(c.text for t in docx_doc.tables for r in t.rows for c in r.cells)
        assert "Synthetic Verified Spec" in docx_cells
        assert "Cl. 3.1" in docx_cells

        wb = load_workbook(io.BytesIO(client.get(f"/api/v1/documents/{d1}/reports/excel").content))
        ws_val = wb["Validation_Results"]
        all_cells = [
            str(ws_val.cell(row=r, column=c).value or "")
            for r in range(2, ws_val.max_row + 1)
            for c in range(1, ws_val.max_column + 1)
        ]
        assert any("Synthetic Verified Spec" in val for val in all_cells)
        assert any("VERIFIED" == val for val in all_cells)
    finally:
        get_settings.cache_clear()


def test_full_pre_phase_c_sqlite_migration_repeated_init_and_fk_preservation(tmp_path: Path) -> None:
    """Pre-Phase-C DB with projects, documents, validations, and observations upgrades safely and idempotently."""
    db_file = tmp_path / "full_legacy.db"
    eng = create_engine(f"sqlite:///{db_file.as_posix()}", future=True)
    with eng.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE projects (id VARCHAR(36) PRIMARY KEY, name VARCHAR(200) NOT NULL, "
                "description TEXT, location VARCHAR(200), highway_number VARCHAR(64), "
                "project_metadata JSON, created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL)"
            )
        )
        conn.execute(
            text(
                "CREATE TABLE documents (id VARCHAR(36) PRIMARY KEY, project_id VARCHAR(36) REFERENCES projects(id) ON DELETE SET NULL, "
                "original_filename VARCHAR(255) NOT NULL, storage_filename VARCHAR(255) NOT NULL UNIQUE, "
                "document_type VARCHAR(32) NOT NULL, file_size_bytes INTEGER NOT NULL, mime_type VARCHAR(128) NOT NULL, "
                "page_count INTEGER NOT NULL DEFAULT 0, total_characters INTEGER NOT NULL DEFAULT 0, "
                "table_count INTEGER NOT NULL DEFAULT 0, warning_count INTEGER NOT NULL DEFAULT 0, "
                "status VARCHAR(32) NOT NULL DEFAULT 'completed', extraction_method VARCHAR(64) NOT NULL DEFAULT 'pymupdf', "
                "extraction_summary JSON, error_message TEXT, uploaded_at DATETIME NOT NULL, processed_at DATETIME, "
                "created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL)"
            )
        )
        conn.execute(
            text(
                "CREATE TABLE validation_results (id VARCHAR(36) PRIMARY KEY, document_id VARCHAR(36) NOT NULL REFERENCES documents(id) ON DELETE CASCADE, "
                "rule_id VARCHAR(64) NOT NULL, rule_name VARCHAR(160) NOT NULL, validation_category VARCHAR(48) NOT NULL, "
                "validation_status VARCHAR(32) NOT NULL, summary TEXT NOT NULL, explanation TEXT NOT NULL, "
                "expected_value TEXT, observed_value TEXT, difference TEXT, tolerance VARCHAR(64), "
                "source_entity_ids JSON NOT NULL, source_references JSON NOT NULL, rule_version VARCHAR(32) NOT NULL, "
                "evaluated_at DATETIME NOT NULL, attributes JSON)"
            )
        )
        conn.execute(
            text("INSERT INTO projects VALUES ('p-1', 'Legacy Proj', NULL, NULL, 'NH-1', NULL, '2026-12-01T00:00:00Z', '2026-12-01T00:00:00Z')")
        )
        conn.execute(
            text(
                "INSERT INTO documents (id, project_id, original_filename, storage_filename, document_type, file_size_bytes, mime_type, uploaded_at, created_at, updated_at) "
                "VALUES ('d-1', 'p-1', 'old.pdf', 'd-1.pdf', 'report', 100, 'application/pdf', '2026-12-01T00:00:00Z', '2026-12-01T00:00:00Z', '2026-12-01T00:00:00Z')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO validation_results VALUES ('v-1', 'd-1', 'VAL-CH-001', 'Chainage', 'chainage', 'PASS', 'OK', 'OK', NULL, NULL, NULL, NULL, '[]', '[]', '1.0.0', '2026-12-01T00:00:00Z', NULL)"
            )
        )

    # Repeated initialization must succeed cleanly
    init_db(eng)
    init_db(eng)

    insp = inspect(eng)
    assert insp.has_table("standards_sources")
    assert "project_id" in {c["name"] for c in insp.get_columns("validation_results")}
    with eng.connect() as conn:
        assert conn.execute(text("SELECT project_id FROM documents WHERE id='d-1'")).scalar_one() == "p-1"
        assert conn.execute(text("SELECT rule_id, project_id FROM validation_results WHERE id='v-1'")).one() == ("VAL-CH-001", None)
