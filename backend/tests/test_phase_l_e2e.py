"""Phase L end-to-end API integration test: auth -> project -> document -> validate -> review -> risk -> reports."""

from io import BytesIO
from pathlib import Path
import uuid
import pymupdf
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import Base, create_db_engine, get_db
from app.core.security import hash_password
from app.main import create_app
from app.models.user import UserRecord


def _make_synthetic_pdf_bytes(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def test_phase_l_full_authenticated_e2e_workflow(tmp_path: Path) -> None:
    db_url = f"sqlite:///{(tmp_path / 'phase_l_e2e.db').as_posix()}"
    engine = create_db_engine(db_url)
    Base.metadata.create_all(bind=engine)

    with Session(engine) as db:
        engineer = UserRecord(
            id=str(uuid.uuid4()),
            email="eng.l@nhai.gov.in",
            hashed_password=hash_password("EngineerPass123!"),
            full_name="NHAI Lead Engineer",
            role="ENGINEER",
            is_active=True,
        )
        outsider = UserRecord(
            id=str(uuid.uuid4()),
            email="outsider.l@nhai.gov.in",
            hashed_password=hash_password("OutsiderPass123!"),
            full_name="Other Engineer",
            role="ENGINEER",
            is_active=True,
        )
        db.add_all([engineer, outsider])
        db.commit()

    test_settings = Settings(
        app_env="test",
        database_url=db_url,
        upload_storage_dir=str(tmp_path / "uploads"),
        temp_upload_dir=str(tmp_path / "tmp_uploads"),
        storage_quarantine_dir=str(tmp_path / "quarantine"),
        jwt_secret_key="phase-l-e2e-test-secret-key-at-least-32-chars",
        ocr_enabled=False,
    )

    app = create_app()

    def _override_db():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: test_settings

    client = TestClient(app)
    try:
        # 1. Unauthenticated /projects returns 401
        assert client.get("/api/v1/projects").status_code == 401

        # 2. Invalid credentials rejected with 401
        bad_login = client.post(
            "/api/v1/auth/login",
            json={"email": "eng.l@nhai.gov.in", "password": "wrong"},
        )
        assert bad_login.status_code == 401

        # 3. Valid login -> JWT + /auth/me
        login_res = client.post(
            "/api/v1/auth/login",
            json={"email": "eng.l@nhai.gov.in", "password": "EngineerPass123!"},
        )
        assert login_res.status_code == 200
        token = login_res.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        me_res = client.get("/api/v1/auth/me", headers=headers)
        assert me_res.status_code == 200
        assert me_res.json()["email"] == "eng.l@nhai.gov.in"

        # 4. Create project, list projects, get project detail
        proj_res = client.post(
            "/api/v1/projects",
            headers=headers,
            json={
                "name": "NH-48 Phase L Corridor",
                "location": "Maharashtra",
                "highway_number": "NH-48",
                "project_metadata": {"consultant_name": "L&T Infra", "corridor_length_km": 42.5, "project_mode": "HAM"},
            },
        )
        assert proj_res.status_code == 201
        project_id = proj_res.json()["id"]

        list_res = client.get("/api/v1/projects", headers=headers)
        assert list_res.status_code == 200
        assert any(p["id"] == project_id for p in list_res.json()["items"])

        # 5. Upload synthetic PDF associated with project + reject non-PDF
        bad_upload = client.post(
            "/api/v1/documents",
            headers=headers,
            files={"file": ("malware.exe", b"MZ-not-a-pdf", "application/octet-stream")},
            data={"document_type": "report", "project_id": project_id},
        )
        assert bad_upload.status_code == 400

        pdf_bytes = _make_synthetic_pdf_bytes(
            "NH-48 DPR Volume 1\nChainage Km 10+000 to Km 25+000\n"
            "Major Bridge MJB-1 span 30m width 12m.\n"
            "Estimated project cost Rs. 450 Crore."
        )
        up_res = client.post(
            "/api/v1/documents",
            headers=headers,
            files={"file": ("nh48_vol1.pdf", pdf_bytes, "application/pdf")},
            data={"document_type": "report", "project_id": project_id},
        )
        assert up_res.status_code == 201
        doc_id = up_res.json()["id"]

        docs_res = client.get(f"/api/v1/projects/{project_id}/documents", headers=headers)
        assert docs_res.status_code == 200
        assert any(d["id"] == doc_id for d in docs_res.json()["items"])

        # 6. Run project validation
        val_res = client.post(f"/api/v1/projects/{project_id}/validate", headers=headers, json={})
        assert val_res.status_code == 200

        # 7. Assess risks, executive summary & reports (JSON, XLSX, PDF)
        assess_res = client.post(f"/api/v1/projects/{project_id}/risks/assess", headers=headers)
        assert assess_res.status_code == 200

        exec_res = client.get(f"/api/v1/projects/{project_id}/executive-summary", headers=headers)
        assert exec_res.status_code == 200
        assert exec_res.json()["documents_assessed"] == 1

        rep_json = client.get(f"/api/v1/projects/{project_id}/reports/risk-register?format=json", headers=headers)
        assert rep_json.status_code == 200
        rep_xlsx = client.get(f"/api/v1/projects/{project_id}/reports/risk-register?format=xlsx", headers=headers)
        assert rep_xlsx.status_code == 200
        wb = load_workbook(BytesIO(rep_xlsx.content))
        assert "Executive Summary" in wb.sheetnames
        rep_pdf = client.get(f"/api/v1/projects/{project_id}/reports/risk-register?format=pdf", headers=headers)
        assert rep_pdf.status_code == 200
        assert rep_pdf.content.startswith(b"%PDF-")

        # 8. Cross-user authorization isolation -> 403
        outsider_login = client.post(
            "/api/v1/auth/login",
            json={"email": "outsider.l@nhai.gov.in", "password": "OutsiderPass123!"},
        )
        outsider_headers = {"Authorization": f"Bearer {outsider_login.json()['access_token']}"}
        assert client.get(f"/api/v1/projects/{project_id}", headers=outsider_headers).status_code == 403
        assert client.get(f"/api/v1/projects/{project_id}/documents", headers=outsider_headers).status_code == 403
    finally:
        engine.dispose()
