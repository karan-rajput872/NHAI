"""Phase F Gate 3 & 5 tests for RBAC, project/document ownership, reviewer scoping, and legacy data isolation."""

from pathlib import Path
from fastapi.testclient import TestClient
import pymupdf
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import create_db_engine, get_db, init_db
from app.core.security import create_access_token
from app.main import create_app
from app.models.document import DocumentRecord
from app.models.project import ProjectRecord
from app.schemas.user import UserCreateRequest
from app.services.auth_service import create_user


def _sample_pdf_bytes() -> bytes:
    doc = pymupdf.open()
    p = doc.new_page()
    p.insert_text((50, 72), "Carriageway Width: 7.0 m\nDesign Speed: 100 km/h")
    data = doc.tobytes()
    doc.close()
    return data


def _setup_env(tmp_path: Path):
    db_path = tmp_path / "authz.db"
    engine = create_db_engine(f"sqlite:///{db_path.as_posix()}")
    init_db(engine)
    SessionFactory = sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=Session)
    test_settings = Settings(
        database_url=f"sqlite:///{db_path.as_posix()}",
        upload_storage_dir=str(tmp_path / "uploads"),
        temp_upload_dir=str(tmp_path / "tmp"),
        jwt_secret_key="test-jwt-secret-key-at-least-32-bytes-long",
    )

    def override_get_db():
        db = SessionFactory()
        try:
            yield db
        finally:
            db.close()

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings
    client = TestClient(app)

    with SessionFactory() as db:
        admin = create_user(db, UserCreateRequest(email="admin@nhai.gov.in", password="AdminPass!1", role="ADMIN"))
        eng_a = create_user(db, UserCreateRequest(email="eng.a@nhai.gov.in", password="EngAPass!1", role="ENGINEER"))
        eng_b = create_user(db, UserCreateRequest(email="eng.b@nhai.gov.in", password="EngBPass!1", role="ENGINEER"))
        rev_1 = create_user(db, UserCreateRequest(email="rev.1@nhai.gov.in", password="Rev1Pass!1", role="REVIEWER"))

    def hdr(uid: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {create_access_token(uid, settings=test_settings)[0]}"}

    return client, engine, SessionFactory, {
        "admin": (admin, hdr(admin.id)),
        "eng_a": (eng_a, hdr(eng_a.id)),
        "eng_b": (eng_b, hdr(eng_b.id)),
        "rev_1": (rev_1, hdr(rev_1.id)),
    }


def test_cross_user_project_document_isolation_and_reviewer_scoping(tmp_path: Path) -> None:
    client, engine, SessionFactory, users = _setup_env(tmp_path)
    try:
        eng_a, hdr_a = users["eng_a"]
        eng_b, hdr_b = users["eng_b"]
        rev_1, hdr_rev = users["rev_1"]
        _, hdr_admin = users["admin"]

        # Unauthenticated requests to protected endpoints return 401
        assert client.get("/api/v1/projects").status_code == 401
        assert client.get("/api/v1/documents").status_code == 401

        # Engineer A creates a project and uploads a document into it
        p_res = client.post("/api/v1/projects", headers=hdr_a, json={"name": "NH-44 A"})
        assert p_res.status_code == 201
        proj_a_id = p_res.json()["id"]
        assert p_res.json()["owner_user_id"] == eng_a.id

        pdf = _sample_pdf_bytes()
        d_res = client.post(
            "/api/v1/documents",
            headers=hdr_a,
            files={"file": ("nh44_a.pdf", pdf, "application/pdf")},
            data={"document_type": "report", "project_id": proj_a_id},
        )
        assert d_res.status_code == 201
        doc_a_id = d_res.json()["id"]
        assert d_res.json()["owner_user_id"] == eng_a.id

        # Engineer B cannot read, update, delete, extract, validate, or export Engineer A's resources (403)
        assert client.get(f"/api/v1/projects/{proj_a_id}", headers=hdr_b).status_code == 403
        assert client.patch(f"/api/v1/projects/{proj_a_id}", headers=hdr_b, json={"name": "Hijack"}).status_code == 403
        assert client.delete(f"/api/v1/projects/{proj_a_id}", headers=hdr_b).status_code == 403
        assert client.get(f"/api/v1/documents/{doc_a_id}", headers=hdr_b).status_code == 403
        assert client.post(f"/api/v1/documents/{doc_a_id}/extract", headers=hdr_b).status_code == 403
        assert client.post(f"/api/v1/documents/{doc_a_id}/validate", headers=hdr_b, json={}).status_code == 403
        assert client.get(f"/api/v1/documents/{doc_a_id}/reports/pdf", headers=hdr_b).status_code == 403
        assert client.delete(f"/api/v1/documents/{doc_a_id}", headers=hdr_b).status_code == 403

        # Engineer B cannot associate Engineer A's document with Engineer B's project
        pb_res = client.post("/api/v1/projects", headers=hdr_b, json={"name": "NH-27 B"})
        proj_b_id = pb_res.json()["id"]
        assert client.post(f"/api/v1/projects/{proj_b_id}/documents/{doc_a_id}", headers=hdr_b).status_code == 403

        # Reviewer cannot create projects, upload documents, or access unassigned project A
        assert client.post("/api/v1/projects", headers=hdr_rev, json={"name": "Rev Proj"}).status_code == 403
        assert (
            client.post(
                "/api/v1/documents",
                headers=hdr_rev,
                files={"file": ("r.pdf", pdf, "application/pdf")},
            ).status_code
            == 403
        )
        assert client.get(f"/api/v1/projects/{proj_a_id}", headers=hdr_rev).status_code == 403
        assert client.get(f"/api/v1/documents/{doc_a_id}", headers=hdr_rev).status_code == 403

        # Engineer A grants Reviewer explicit membership on Project A
        mem_res = client.post(
            f"/api/v1/projects/{proj_a_id}/members",
            headers=hdr_a,
            json={"user_id": rev_1.id, "membership_role": "REVIEWER"},
        )
        assert mem_res.status_code == 201

        # Reviewer can now read Project A, Document A, and export reports, but still cannot delete or access Project B
        assert client.get(f"/api/v1/projects/{proj_a_id}", headers=hdr_rev).status_code == 200
        assert client.get(f"/api/v1/documents/{doc_a_id}", headers=hdr_rev).status_code == 200
        assert client.get(f"/api/v1/documents/{doc_a_id}/reports/pdf", headers=hdr_rev).status_code == 200
        assert client.delete(f"/api/v1/documents/{doc_a_id}", headers=hdr_rev).status_code == 403
        assert client.get(f"/api/v1/projects/{proj_b_id}", headers=hdr_rev).status_code == 403

        # List endpoints scope strictly to accessible resources
        assert len(client.get("/api/v1/projects", headers=hdr_b).json()["items"]) == 1
        assert client.get("/api/v1/documents", headers=hdr_b).json()["total_records"] == 0
        assert client.get("/api/v1/projects", headers=hdr_admin).json()["total_records"] == 2
    finally:
        engine.dispose()


def test_unassigned_legacy_records_restricted_to_admin(tmp_path: Path) -> None:
    client, engine, SessionFactory, users = _setup_env(tmp_path)
    try:
        _, hdr_a = users["eng_a"]
        _, hdr_rev = users["rev_1"]
        _, hdr_admin = users["admin"]

        legacy_proj_id = "11111111-1111-1111-1111-111111111111"
        legacy_doc_id = "22222222-2222-2222-2222-222222222222"
        with SessionFactory() as db:
            db.add(ProjectRecord(id=legacy_proj_id, name="Legacy Pre-Phase F Project", owner_user_id=None))
            db.add(
                DocumentRecord(
                    id=legacy_doc_id,
                    project_id=legacy_proj_id,
                    owner_user_id=None,
                    original_filename="legacy.pdf",
                    storage_filename="legacy.pdf",
                    document_type="report",
                    file_size_bytes=512,
                    mime_type="application/pdf",
                )
            )
            db.commit()

        # Ordinary users cannot access or list unassigned legacy records
        assert client.get(f"/api/v1/projects/{legacy_proj_id}", headers=hdr_a).status_code == 403
        assert client.get(f"/api/v1/documents/{legacy_doc_id}", headers=hdr_a).status_code == 403
        assert client.get(f"/api/v1/documents/{legacy_doc_id}", headers=hdr_rev).status_code == 403
        assert client.get("/api/v1/projects", headers=hdr_a).json()["total_records"] == 0
        assert client.get("/api/v1/documents", headers=hdr_a).json()["total_records"] == 0

        # Admin can inspect and transfer legacy project ownership
        assert client.get(f"/api/v1/projects/{legacy_proj_id}", headers=hdr_admin).status_code == 200
        assert client.get(f"/api/v1/documents/{legacy_doc_id}", headers=hdr_admin).status_code == 200
    finally:
        engine.dispose()
