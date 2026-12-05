"""End-to-end authentication & 5-PDF upload verification tests (Step 6 A-E + CORS)."""

from pathlib import Path
import uuid
import jwt as pyjwt
import pymupdf
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import Base, create_db_engine, get_db
from app.core.security import create_access_token, hash_password
from app.main import create_app
from app.models.document import DocumentRecord
from app.models.user import UserRecord


def _make_synthetic_pdf_bytes(title: str, body: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), f"{title}\n{body}")
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


FIVE_SYNTHETIC_DPR_SAMPLES = [
    (
        "01_Main_DPR_Report.pdf",
        "report",
        "NH-753B Draft DPR Main Report. Chainage Km 0+000 to Km 42+500. 4-Laning Project.",
    ),
    (
        "02_Schedule_A_Project_Facilities.pdf",
        "schedule",
        "Schedule A Site of the Project Highway NH-753B Length 42.500 km.",
    ),
    (
        "03_Schedule_B_Design_Standards.pdf",
        "schedule",
        "Schedule B Development of Project Highway IRC:SP:84-2019 Design Speed 100 kmph.",
    ),
    (
        "04_BOQ_Cost_Abstract.pdf",
        "boq",
        "Bill of Quantities Abstract. Total Civil Cost Rs. 645.50 Crore.",
    ),
    (
        "05_Pavement_Design_Report.pdf",
        "report",
        "Flexible Pavement Design IRC:37-2018. Design CBR 8 percent. MSA 45.",
    ),
]


def _setup_test_app(tmp_path: Path):
    db_url = f"sqlite:///{(tmp_path / 'auth_upload_flow.db').as_posix()}"
    engine = create_db_engine(db_url)
    Base.metadata.create_all(bind=engine)

    with Session(engine) as db:
        demo_eng_id = str(uuid.uuid4())
        demo_engineer = UserRecord(
            id=demo_eng_id,
            email="demo.engineer@nhai.gov.in",
            hashed_password=hash_password("DemoEngPass#2026"),
            full_name="NHAI Demo Engineer",
            role="ENGINEER",
            is_active=True,
        )
        other_engineer = UserRecord(
            id=str(uuid.uuid4()),
            email="other.engineer@nhai.gov.in",
            hashed_password=hash_password("OtherEngPass#2026"),
            full_name="Other Engineer",
            role="ENGINEER",
            is_active=True,
        )
        reviewer = UserRecord(
            id=str(uuid.uuid4()),
            email="reviewer@nhai.gov.in",
            hashed_password=hash_password("ReviewerPass#2026"),
            full_name="NHAI Reviewer",
            role="REVIEWER",
            is_active=True,
        )
        db.add_all([demo_engineer, other_engineer, reviewer])
        db.commit()

    test_settings = Settings(
        app_env="test",
        database_url=db_url,
        upload_storage_dir=str(tmp_path / "uploads"),
        temp_upload_dir=str(tmp_path / "tmp_uploads"),
        storage_quarantine_dir=str(tmp_path / "quarantine"),
        jwt_secret_key="auth-upload-flow-test-secret-key-at-least-32-bytes",
        cors_origins="http://localhost:5173,https://highwayauthority.vercel.app",
        ocr_enabled=False,
    )

    app = create_app()

    def _override_db():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: test_settings
    return TestClient(app), engine, test_settings, demo_eng_id


def test_complete_auth_upload_retry_expiry_role_and_isolation(tmp_path: Path) -> None:
    client, engine, test_settings, demo_eng_id = _setup_test_app(tmp_path)
    try:
        sample_files = [
            (fname, doc_type, _make_synthetic_pdf_bytes(fname, text))
            for fname, doc_type, text in FIVE_SYNTHETIC_DPR_SAMPLES
        ]

        # Test A: Unauthenticated upload -> clear 401, file is NOT processed or persisted
        for fname, doc_type, pdf_bytes in sample_files:
            res_proc = client.post(
                "/api/v1/documents/process",
                files={"file": (fname, pdf_bytes, "application/pdf")},
            )
            assert res_proc.status_code == 401
            assert res_proc.json()["detail"] == "Authentication credentials were not provided."
            assert res_proc.headers.get("www-authenticate") == "Bearer"

            res_persist = client.post(
                "/api/v1/documents",
                files={"file": (fname, pdf_bytes, "application/pdf")},
                data={"document_type": doc_type},
            )
            assert res_persist.status_code == 401
            assert res_persist.json()["detail"] == "Authentication credentials were not provided."

        with Session(engine) as db:
            assert db.query(DocumentRecord).count() == 0

        # Test CORS preflight for Authorization + multipart upload
        cors_res = client.options(
            "/api/v1/documents/process",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "authorization,content-type",
            },
        )
        assert cors_res.status_code == 200
        assert cors_res.headers.get("access-control-allow-origin") == "http://localhost:5173"
        allowed_headers = (cors_res.headers.get("access-control-allow-headers") or "").lower()
        assert "authorization" in allowed_headers

        # Test D: Invalid & expired tokens -> clear 401 authentication error
        expired_token, _ = create_access_token(
            demo_eng_id,
            settings=test_settings,
            expires_minutes=-5,
        )
        bad_sig_token = pyjwt.encode(
            {"sub": demo_eng_id, "iat": 1700000000, "exp": 9999999999},
            "wrong-signing-key-at-least-32-chars-long",
            algorithm="HS256",
        )
        for bad_tok in ("not.a.valid.jwt", bad_sig_token, expired_token):
            err_res = client.post(
                "/api/v1/documents/process",
                headers={"Authorization": f"Bearer {bad_tok}"},
                files={"file": (sample_files[0][0], sample_files[0][2], "application/pdf")},
            )
            assert err_res.status_code == 401
            assert err_res.json()["detail"] == "Invalid or expired authentication token."

        # Test E: Unauthorized role (REVIEWER) -> 403 Forbidden
        rev_login = client.post(
            "/api/v1/auth/login",
            json={"email": "reviewer@nhai.gov.in", "password": "ReviewerPass#2026"},
        )
        assert rev_login.status_code == 200
        rev_headers = {"Authorization": f"Bearer {rev_login.json()['access_token']}"}
        assert (
            client.post(
                "/api/v1/documents/process",
                headers=rev_headers,
                files={"file": (sample_files[0][0], sample_files[0][2], "application/pdf")},
            ).status_code
            == 403
        )
        assert (
            client.post(
                "/api/v1/documents",
                headers=rev_headers,
                files={"file": (sample_files[0][0], sample_files[0][2], "application/pdf")},
                data={"document_type": "report"},
            ).status_code
            == 403
        )

        # Test B & C: Sign in with controlled demo ENGINEER account, create scoped workspace,
        # upload all 5 synthetic DPR SENTRY PDFs, and verify retry with valid Bearer credentials.
        login_res = client.post(
            "/api/v1/auth/login",
            json={"email": "demo.engineer@nhai.gov.in", "password": "DemoEngPass#2026"},
        )
        assert login_res.status_code == 200
        demo_headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}

        proj_res = client.post(
            "/api/v1/projects",
            headers=demo_headers,
            json={
                "name": "NH-753B Hackathon Demo Workspace",
                "location": "Gujarat",
                "highway_number": "NH-753B",
                "project_metadata": {
                    "consultant_name": "DPR SENTRY Demo",
                    "corridor_length_km": 42.5,
                    "project_mode": "EPC",
                },
            },
        )
        assert proj_res.status_code == 201
        demo_project_id = proj_res.json()["id"]

        uploaded_doc_ids: list[str] = []
        for fname, doc_type, pdf_bytes in sample_files:
            proc_res = client.post(
                "/api/v1/documents/process",
                headers=demo_headers,
                files={"file": (fname, pdf_bytes, "application/pdf")},
            )
            assert proc_res.status_code == 200
            proc_body = proc_res.json()
            assert proc_body["document_name"] == fname
            assert proc_body["page_count"] == 1
            assert proc_body["total_characters"] > 0

            persist_res = client.post(
                "/api/v1/documents",
                headers=demo_headers,
                files={"file": (fname, pdf_bytes, "application/pdf")},
                data={"document_type": doc_type, "project_id": demo_project_id},
            )
            assert persist_res.status_code == 201
            uploaded_doc_ids.append(persist_res.json()["id"])

        # Test C (Retry after 401): fail with expired token, re-login, retry upload -> 200
        retry_fail = client.post(
            "/api/v1/documents/process",
            headers={"Authorization": f"Bearer {expired_token}"},
            files={"file": (sample_files[0][0], sample_files[0][2], "application/pdf")},
        )
        assert retry_fail.status_code == 401
        relogin_res = client.post(
            "/api/v1/auth/login",
            json={"email": "demo.engineer@nhai.gov.in", "password": "DemoEngPass#2026"},
        )
        assert relogin_res.status_code == 200
        fresh_headers = {"Authorization": f"Bearer {relogin_res.json()['access_token']}"}
        retry_ok = client.post(
            "/api/v1/documents/process",
            headers=fresh_headers,
            files={"file": (sample_files[0][0], sample_files[0][2], "application/pdf")},
        )
        assert retry_ok.status_code == 200

        # Cross-user isolation: another ENGINEER cannot see or access demo workspace documents
        other_login = client.post(
            "/api/v1/auth/login",
            json={"email": "other.engineer@nhai.gov.in", "password": "OtherEngPass#2026"},
        )
        assert other_login.status_code == 200
        other_headers = {"Authorization": f"Bearer {other_login.json()['access_token']}"}
        assert client.get("/api/v1/projects", headers=other_headers).json()["items"] == []
        assert client.get("/api/v1/documents", headers=other_headers).json()["items"] == []
        assert client.get(f"/api/v1/projects/{demo_project_id}", headers=other_headers).status_code == 403
        for doc_id in uploaded_doc_ids:
            assert client.get(f"/api/v1/documents/{doc_id}", headers=other_headers).status_code == 403

        # Demo ENGINEER cannot access ADMIN routes (not a shared admin token)
        assert client.get("/api/v1/admin/diagnostics", headers=fresh_headers).status_code == 403
        assert client.get("/api/v1/users", headers=fresh_headers).status_code == 403
    finally:
        engine.dispose()
