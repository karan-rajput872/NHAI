"""Isolated guest workspace workflow, cross-guest isolation, and admin boundary tests."""

from io import BytesIO
from pathlib import Path
import pymupdf
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import Base, create_db_engine, get_db
from app.main import create_app


def _make_synthetic_pdf_bytes(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def test_guest_workspace_full_workflow_isolation_and_admin_boundaries(tmp_path: Path) -> None:
    db_url = f"sqlite:///{(tmp_path / 'guest_workspace.db').as_posix()}"
    engine = create_db_engine(db_url)
    Base.metadata.create_all(bind=engine)

    test_settings = Settings(
        app_env="test",
        database_url=db_url,
        upload_storage_dir=str(tmp_path / "uploads"),
        temp_upload_dir=str(tmp_path / "tmp_uploads"),
        storage_quarantine_dir=str(tmp_path / "quarantine"),
        jwt_secret_key="guest-workspace-test-secret-key-at-least-32-chars",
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
        # 1. Unauthenticated requests to protected endpoints still return 401
        assert client.get("/api/v1/projects").status_code == 401

        # 2. Establish Guest A workspace without signing in
        guest_a_res = client.post("/api/v1/auth/guest")
        assert guest_a_res.status_code == 200
        guest_a_data = guest_a_res.json()
        assert guest_a_data["user"]["role"] == "ENGINEER"
        assert guest_a_data["user"]["full_name"] == "Guest Workspace"
        headers_a = {"Authorization": f"Bearer {guest_a_data['access_token']}"}

        # Resuming session via /auth/me returns the same guest identity
        me_a = client.get("/api/v1/auth/me", headers=headers_a)
        assert me_a.status_code == 200
        assert me_a.json()["id"] == guest_a_data["user"]["id"]

        # 3. Guest cannot access ADMIN endpoints
        assert client.get("/api/v1/admin/diagnostics", headers=headers_a).status_code == 403
        assert client.get("/api/v1/admin/storage/health", headers=headers_a).status_code == 403

        # 4. Guest A creates a project and uploads a synthetic DPR PDF
        proj_res = client.post(
            "/api/v1/projects",
            headers=headers_a,
            json={
                "name": "Guest NH-44 Corridor",
                "location": "Telangana",
                "highway_number": "NH-44",
                "project_metadata": {
                    "consultant_name": "Guest Demo Infra",
                    "corridor_length_km": 28.0,
                    "project_mode": "EPC",
                },
            },
        )
        assert proj_res.status_code == 201
        project_id = proj_res.json()["id"]

        list_a = client.get("/api/v1/projects", headers=headers_a)
        assert list_a.status_code == 200
        assert any(p["id"] == project_id for p in list_a.json()["items"])

        pdf_bytes = _make_synthetic_pdf_bytes(
            "NH-44 DPR Volume 1\nChainage Km 0+000 to Km 28+000\n"
            "Major Bridge MJB-1 span 30m width 12m.\n"
            "Estimated project cost Rs. 320 Crore."
        )
        up_res = client.post(
            "/api/v1/documents",
            headers=headers_a,
            files={"file": ("nh44_guest.pdf", pdf_bytes, "application/pdf")},
            data={"document_type": "report", "project_id": project_id},
        )
        assert up_res.status_code == 201
        doc_id = up_res.json()["id"]

        # 5. Guest A runs project extraction, validation, risk assessment, executive summary & exports
        ext_post = client.post(f"/api/v1/projects/{project_id}/extract", headers=headers_a)
        assert ext_post.status_code == 200
        assert ext_post.json()["total_documents"] == 1
        assert ext_post.json()["total_entities"] >= 1

        ext_get = client.get(f"/api/v1/projects/{project_id}/extraction", headers=headers_a)
        assert ext_get.status_code == 200
        assert ext_get.json()["total_entities"] == ext_post.json()["total_entities"]

        val_res = client.post(f"/api/v1/projects/{project_id}/validate", headers=headers_a, json={})
        assert val_res.status_code == 200

        assess_res = client.post(f"/api/v1/projects/{project_id}/risks/assess", headers=headers_a)
        assert assess_res.status_code == 200

        exec_res = client.get(f"/api/v1/projects/{project_id}/executive-summary", headers=headers_a)
        assert exec_res.status_code == 200
        assert exec_res.json()["documents_assessed"] == 1

        rep_json = client.get(
            f"/api/v1/projects/{project_id}/reports/risk-register?format=json",
            headers=headers_a,
        )
        assert rep_json.status_code == 200
        rep_xlsx = client.get(
            f"/api/v1/projects/{project_id}/reports/risk-register?format=xlsx",
            headers=headers_a,
        )
        assert rep_xlsx.status_code == 200
        wb = load_workbook(BytesIO(rep_xlsx.content))
        assert "Executive Summary" in wb.sheetnames
        rep_pdf = client.get(
            f"/api/v1/projects/{project_id}/reports/risk-register?format=pdf",
            headers=headers_a,
        )
        assert rep_pdf.status_code == 200
        assert rep_pdf.content.startswith(b"%PDF-")

        # 6. Independent Guest B cannot see or access Guest A's project, document, or exports
        guest_b_res = client.post("/api/v1/auth/guest")
        assert guest_b_res.status_code == 200
        guest_b_data = guest_b_res.json()
        assert guest_b_data["user"]["id"] != guest_a_data["user"]["id"]
        headers_b = {"Authorization": f"Bearer {guest_b_data['access_token']}"}

        list_b = client.get("/api/v1/projects", headers=headers_b)
        assert list_b.status_code == 200
        assert list_b.json()["items"] == []

        assert client.get(f"/api/v1/projects/{project_id}", headers=headers_b).status_code == 403
        assert client.get(f"/api/v1/projects/{project_id}/extraction", headers=headers_b).status_code == 403
        assert client.get(f"/api/v1/projects/{project_id}/documents", headers=headers_b).status_code == 403
        assert client.get(f"/api/v1/documents/{doc_id}", headers=headers_b).status_code == 403
        assert client.get(f"/api/v1/documents/{doc_id}/download", headers=headers_b).status_code == 403
        dl_a = client.get(f"/api/v1/documents/{doc_id}/download", headers=headers_a)
        assert dl_a.status_code == 200
        assert dl_a.content.startswith(b"%PDF-")
        assert client.get(f"/api/v1/projects/{project_id}/reviews", headers=headers_b).status_code == 403
        assert (
            client.get(
                f"/api/v1/projects/{project_id}/reports/risk-register?format=json",
                headers=headers_b,
            ).status_code
            == 403
        )
    finally:
        engine.dispose()
