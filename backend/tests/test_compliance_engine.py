"""C2.2-C2.9 tests: Compliance gate, VAL-REQ-001, traceability, project integration, reports, and migration."""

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
from app.models.extracted_entity import ExtractedEntityRecord
from app.models.standard_source import StandardSourceRecord
from app.validation.base import ValidationContext, ValidationFindingCandidate, ValidationRule
from app.validation.registry import RuleRegistry


def _build_pdf(text_content: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((60, 72), text_content)
    data = doc.tobytes()
    doc.close()
    return data


def _setup_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "compliance_test.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("UPLOAD_STORAGE_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("TEMP_UPLOAD_DIR", str(tmp_path / "tmp"))
    monkeypatch.setenv("OCR_ENABLED", "false")
    monkeypatch.setenv("STANDARDS_ADMIN_VERIFICATION_ENABLED", "true")
    monkeypatch.setenv("STANDARDS_ADMIN_TOKEN", "test-secret")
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


def test_source_verification_gate_and_applicability_in_registry() -> None:
    """STANDARDS_COMPLIANCE rules are blocked as NOT_EVALUATED when source is missing/unverified."""

    class _SyntheticComplianceRule(ValidationRule):
        rule_id = "TEST-COMP-001"
        rule_name = "Synthetic Test Compliance Rule"
        description = "Test-only compliance rule fixture."
        category = "road_geometry"
        domain = "road_geometry"
        rule_kind = "STANDARDS_COMPLIANCE"
        applicable_entity_types = ("road_geometry",)
        required_fields = ("carriageway_width",)
        required_source_ids = ("TEST-SRC-1",)
        applicable_document_types = ("report",)

        def evaluate(self, entities, context):
            return [
                ValidationFindingCandidate(
                    rule_id=self.rule_id,
                    rule_name=self.rule_name,
                    validation_category=self.category,
                    validation_status="PASS",
                    summary="Evaluated",
                    explanation="Evaluated with verified source",
                )
            ]

    reg = RuleRegistry([_SyntheticComplianceRule()])

    # 1. Missing source -> NOT_EVALUATED (SOURCE_UNVERIFIED)
    res_missing = reg.run_all([], ValidationContext(primary_document_id="d1", compared_document_ids=["d1"], document_type="report"))
    assert res_missing[0].validation_status == "NOT_EVALUATED"
    assert res_missing[0].attributes["evaluation_reason"] == "SOURCE_UNVERIFIED"

    # 2. Unverified source -> NOT_EVALUATED
    unverified = StandardSourceRecord(
        id="src-1",
        source_code="TEST-SRC-1",
        authority="TEST",
        document_title="Synthetic Spec",
        document_code="T-1",
        edition="2026",
        clause_reference="Cl. 1",
        requirement_summary="Test",
        verification_status="SOURCE_UNVERIFIED",
    )
    res_unver = reg.run_all(
        [],
        ValidationContext(
            primary_document_id="d1",
            compared_document_ids=["d1"],
            document_type="report",
            registered_sources={"TEST-SRC-1": unverified},
        ),
    )
    assert res_unver[0].validation_status == "NOT_EVALUATED"
    assert res_unver[0].attributes["source_verification_status"] == "SOURCE_UNVERIFIED"

    # 3. Verified source + inapplicable document type -> NOT_EVALUATED (NOT_APPLICABLE)
    verified = StandardSourceRecord(
        id="src-1",
        source_code="TEST-SRC-1",
        authority="TEST",
        document_title="Synthetic Spec",
        document_code="T-1",
        edition="2026",
        clause_reference="Cl. 1",
        requirement_summary="Test",
        verification_status="VERIFIED",
    )
    res_inapp = reg.run_all(
        [],
        ValidationContext(
            primary_document_id="d1",
            compared_document_ids=["d1"],
            document_type="drawing",
            registered_sources={"TEST-SRC-1": verified},
        ),
    )
    assert res_inapp[0].validation_status == "NOT_EVALUATED"
    assert res_inapp[0].attributes["evaluation_reason"] == "NOT_APPLICABLE"

    # 4. Verified source + applicable doc type -> evaluates deterministically
    res_ok = reg.run_all(
        [],
        ValidationContext(
            primary_document_id="d1",
            compared_document_ids=["d1"],
            document_type="report",
            registered_sources={"TEST-SRC-1": verified},
        ),
    )
    assert res_ok[0].validation_status == "PASS"
    assert res_ok[0].attributes["evaluation_trace"]["rule_kind"] == "STANDARDS_COMPLIANCE"


def test_end_to_end_project_compliance_traceability_and_reports(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verified synthetic source drives VAL-REQ-001 PASS/FAIL across project, preserves snapshot, and renders in PDF/DOCX/XLSX."""
    client, _ = _setup_client(tmp_path, monkeypatch)
    try:
        # Register & verify a synthetic test-only standard
        src = client.post(
            "/api/v1/standards",
            json={
                "source_code": "SYNTH-TEST-CW-01",
                "authority": "SYNTHETIC_TEST_ONLY",
                "document_title": "Synthetic Test Carriageway Width Fixture",
                "document_code": "SYNTH-001",
                "edition": "2026-TEST",
                "publication_year": 2026,
                "clause_reference": "Clause T-1.0",
                "requirement_summary": "Test-only minimum carriageway width >= 7.0 m.",
                "source_uri": "https://example.invalid/synth-001",
            },
        ).json()
        assert client.post(
            f"/api/v1/standards/{src['id']}/verify",
            headers={"X-Standards-Admin-Token": "test-secret"},
            json={"verifier_id": "test-verifier", "verification_notes": "Test fixture verified"},
        ).status_code == 200

        # Also register an unverified source
        unver_src = client.post(
            "/api/v1/standards",
            json={
                "source_code": "SYNTH-TEST-UNVER",
                "authority": "SYNTHETIC_TEST_ONLY",
                "document_title": "Unverified Test Fixture",
                "document_code": "SYNTH-002",
                "edition": "2026-TEST",
                "clause_reference": "Clause T-2.0",
                "requirement_summary": "Should block evaluation.",
            },
        ).json()

        proj_id = client.post("/api/v1/projects", json={"name": "Compliance Project"}).json()["id"]
        d1 = client.post(
            "/api/v1/documents",
            files={"file": ("vol1.pdf", _build_pdf("Carriageway Width: 7.0 m\nChainage: Km 0+000 to Km 5+000"), "application/pdf")},
            data={"document_type": "report"},
        ).json()["id"]
        d2 = client.post(
            "/api/v1/documents",
            files={"file": ("vol2.pdf", _build_pdf("Carriageway Width: 6.5 m"), "application/pdf")},
            data={"document_type": "schedule"},
        ).json()["id"]

        for did in (d1, d2):
            assert client.post(f"/api/v1/documents/{did}/extract").status_code == 200
            assert client.post(f"/api/v1/projects/{proj_id}/documents/{did}").status_code == 200

        # Run project-level validation with verified + unverified requirement
        val_res = client.post(
            f"/api/v1/projects/{proj_id}/validate",
            json={
                "explicit_requirements": [
                    {
                        "source_id": src["id"],
                        "standard_name": "Synthetic Test Carriageway Width Fixture",
                        "clause_reference": "Clause T-1.0",
                        "requirement_summary": "Test-only minimum carriageway width >= 7.0 m.",
                        "target_field": "carriageway_width",
                        "min_value": 7.0,
                        "expected_unit": "m",
                    },
                    {
                        "source_id": unver_src["id"],
                        "standard_name": "Unverified Test Fixture",
                        "clause_reference": "Clause T-2.0",
                        "requirement_summary": "Blocked check.",
                        "target_field": "carriageway_width",
                        "min_value": 7.0,
                        "expected_unit": "m",
                    },
                ]
            },
        )
        assert val_res.status_code == 200

        req_items = client.get(
            f"/api/v1/documents/{d1}/validations?validation_category=engineering_requirement"
        ).json()["items"]
        assert len(req_items) == 3  # d1 PASS, d2 FAIL, unverified NOT_EVALUATED
        assert all(r["project_id"] == proj_id for r in req_items)

        statuses = {r["validation_status"] for r in req_items}
        assert statuses == {"PASS", "FAIL", "NOT_EVALUATED"}

        not_eval = next(r for r in req_items if r["validation_status"] == "NOT_EVALUATED")
        assert not_eval["attributes"]["evaluation_trace"]["source_verification_status"] == "SOURCE_UNVERIFIED"

        # Deprecate verified source -> historical results remain intact
        assert client.post(
            f"/api/v1/standards/{src['id']}/deprecate",
            headers={"X-Standards-Admin-Token": "test-secret"},
            json={"reason": "Test deprecation"},
        ).status_code == 200
        hist = client.get(
            f"/api/v1/documents/{d1}/validations?validation_category=engineering_requirement"
        ).json()["items"]
        pass_hist = next(r for r in hist if r["validation_status"] == "PASS")
        assert pass_hist["attributes"]["evaluation_trace"]["source_snapshot"]["verification_status"] == "VERIFIED"

        # Domain readiness endpoint
        rd = client.get(f"/api/v1/standards/readiness?document_id={d1}")
        assert rd.status_code == 200
        assert len(rd.json()["domains"]) == 6

        # Generate observations & download PDF, DOCX, XLSX (verify Compliance_Register sheet)
        assert client.post(f"/api/v1/documents/{d1}/observations/generate").status_code == 200

        pdf_res = client.get(f"/api/v1/documents/{d1}/reports/pdf")
        assert pdf_res.status_code == 200
        assert pdf_res.content.startswith(b"%PDF-")

        docx_res = client.get(f"/api/v1/documents/{d1}/reports/docx")
        assert docx_res.status_code == 200
        docx_doc = DocxDocument(io.BytesIO(docx_res.content))
        assert any("Compliance & Validation Traceability Register" in p.text for p in docx_doc.paragraphs)

        xlsx_res = client.get(f"/api/v1/documents/{d1}/reports/excel")
        assert xlsx_res.status_code == 200
        wb = load_workbook(io.BytesIO(xlsx_res.content))
        assert wb.sheetnames == ["Summary", "Validation_Results", "Observations", "Evidence_Register"]
        val_ws = wb["Validation_Results"]
        headers = [val_ws.cell(row=1, column=c).value for c in range(1, val_ws.max_column + 1)]
        assert "Verification Status" in headers
        assert "Standard Title" in headers
        assert val_ws.max_row >= 2
    finally:
        get_settings.cache_clear()


def test_pre_phase_c_validation_results_additive_migration(tmp_path: Path) -> None:
    """init_db() safely adds validation_results.project_id to pre-Phase-C DBs without losing rows."""
    db_file = tmp_path / "legacy_val.db"
    legacy_engine = create_engine(f"sqlite:///{db_file.as_posix()}", future=True)
    with legacy_engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE validation_results (
                    id VARCHAR(36) PRIMARY KEY,
                    document_id VARCHAR(36) NOT NULL,
                    rule_id VARCHAR(64) NOT NULL,
                    rule_name VARCHAR(160) NOT NULL,
                    validation_category VARCHAR(48) NOT NULL,
                    validation_status VARCHAR(32) NOT NULL,
                    summary TEXT NOT NULL,
                    explanation TEXT NOT NULL,
                    expected_value TEXT,
                    observed_value TEXT,
                    difference TEXT,
                    tolerance VARCHAR(64),
                    source_entity_ids JSON NOT NULL,
                    source_references JSON NOT NULL,
                    rule_version VARCHAR(32) NOT NULL,
                    evaluated_at DATETIME NOT NULL,
                    attributes JSON
                )
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO validation_results (
                    id, document_id, rule_id, rule_name, validation_category,
                    validation_status, summary, explanation, source_entity_ids,
                    source_references, rule_version, evaluated_at
                ) VALUES (
                    '22222222-2222-2222-2222-222222222222', 'doc-1', 'VAL-CH-001',
                    'Chainage', 'chainage', 'PASS', 'OK', 'OK', '[]', '[]', '1.0.0',
                    '2026-12-01T00:00:00Z'
                )
                """
            )
        )

    init_db(legacy_engine)
    cols = {c["name"] for c in inspect(legacy_engine).get_columns("validation_results")}
    assert "project_id" in cols
    assert inspect(legacy_engine).has_table("standards_sources")
    with legacy_engine.connect() as conn:
        row = conn.execute(
            text("SELECT rule_id, project_id FROM validation_results WHERE id = '22222222-2222-2222-2222-222222222222'")
        ).one()
        assert row == ("VAL-CH-001", None)
