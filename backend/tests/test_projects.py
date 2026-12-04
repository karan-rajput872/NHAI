"""Phase B tests: project CRUD, document association, safe migration, integrity, and validation."""

from pathlib import Path
from fastapi.testclient import TestClient
import pymupdf
import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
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


def _setup_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "projects_test.db"
    upload_dir = tmp_path / "uploads"
    temp_dir = tmp_path / "tmp_uploads"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("UPLOAD_STORAGE_DIR", str(upload_dir))
    monkeypatch.setenv("TEMP_UPLOAD_DIR", str(temp_dir))
    monkeypatch.setenv("OCR_ENABLED", "false")
    get_settings.cache_clear()

    engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    init_db(engine)
    SessionFactory = sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=Session)

    def override_get_db():
        db = SessionFactory()
        try:
            yield db
        finally:
            db.close()

    app = create_app()
    install_test_admin_auth(app)
    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app), engine


def test_safe_additive_migration_preserves_existing_documents(tmp_path: Path) -> None:
    """init_db() safely adds documents.project_id to an existing pre-project SQLite DB."""
    db_file = tmp_path / "legacy.db"
    legacy_engine = create_engine(f"sqlite:///{db_file.as_posix()}", future=True)
    with legacy_engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE documents (
                    id VARCHAR(36) PRIMARY KEY,
                    original_filename VARCHAR(255) NOT NULL,
                    storage_filename VARCHAR(255) NOT NULL UNIQUE,
                    document_type VARCHAR(32) NOT NULL,
                    file_size_bytes INTEGER NOT NULL,
                    mime_type VARCHAR(128) NOT NULL,
                    page_count INTEGER NOT NULL DEFAULT 0,
                    total_characters INTEGER NOT NULL DEFAULT 0,
                    table_count INTEGER NOT NULL DEFAULT 0,
                    warning_count INTEGER NOT NULL DEFAULT 0,
                    status VARCHAR(32) NOT NULL DEFAULT 'completed',
                    extraction_method VARCHAR(64) NOT NULL DEFAULT 'pymupdf+pdfplumber',
                    extraction_summary JSON,
                    error_message TEXT,
                    uploaded_at DATETIME NOT NULL,
                    processed_at DATETIME,
                    created_at DATETIME NOT NULL,
                    updated_at DATETIME NOT NULL
                )
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO documents (
                    id, original_filename, storage_filename, document_type,
                    file_size_bytes, mime_type, uploaded_at, created_at, updated_at
                ) VALUES (
                    '11111111-1111-1111-1111-111111111111',
                    'legacy_dpr.pdf', '11111111-1111-1111-1111-111111111111.pdf',
                    'report', 1024, 'application/pdf',
                    '2026-12-01T00:00:00Z', '2026-12-01T00:00:00Z', '2026-12-01T00:00:00Z'
                )
                """
            )
        )

    init_db(legacy_engine)
    cols = {c["name"] for c in inspect(legacy_engine).get_columns("documents")}
    assert "project_id" in cols
    assert inspect(legacy_engine).has_table("projects")

    with legacy_engine.connect() as conn:
        row = conn.execute(
            text("SELECT original_filename, project_id FROM documents WHERE id = '11111111-1111-1111-1111-111111111111'")
        ).one()
        assert row[0] == "legacy_dpr.pdf"
        assert row[1] is None


def test_project_crud_and_validation_errors(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Project create, list, search, get, patch, delete, and invalid input checks."""
    client, _ = _setup_client(tmp_path, monkeypatch)
    try:
        bad = client.post("/api/v1/projects", json={"name": "   "})
        assert bad.status_code == 422

        c_res = client.post(
            "/api/v1/projects",
            json={
                "name": "NH-48 Four Laning Package II",
                "description": "Main DPR and BOQ volumes",
                "location": "Maharashtra",
                "highway_number": "NH-48",
                "project_metadata": {"stretch_km": 42.5},
            },
        )
        assert c_res.status_code == 201
        proj = c_res.json()
        pid = proj["id"]
        assert proj["document_count"] == 0

        list_res = client.get("/api/v1/projects?search=NH-48")
        assert list_res.status_code == 200
        assert list_res.json()["total_records"] == 1

        get_res = client.get(f"/api/v1/projects/{pid}")
        assert get_res.status_code == 200
        assert get_res.json()["location"] == "Maharashtra"

        upd_res = client.patch(
            f"/api/v1/projects/{pid}",
            json={"location": "Gujarat", "description": "Updated scope"},
        )
        assert upd_res.status_code == 200
        assert upd_res.json()["location"] == "Gujarat"

        assert client.get("/api/v1/projects/not-a-uuid").status_code == 400
        assert client.get("/api/v1/projects/00000000-0000-0000-0000-000000000000").status_code == 404

        del_res = client.delete(f"/api/v1/projects/{pid}")
        assert del_res.status_code == 200
        assert del_res.json()["deleted"] is True
        assert client.get(f"/api/v1/projects/{pid}").status_code == 404
    finally:
        get_settings.cache_clear()


def test_document_association_and_integrity_on_delete(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Association enforces single-project ownership; deleting project preserves documents and deleting doc preserves project."""
    client, _ = _setup_client(tmp_path, monkeypatch)
    try:
        p1 = client.post("/api/v1/projects", json={"name": "Project Alpha"}).json()["id"]
        p2 = client.post("/api/v1/projects", json={"name": "Project Beta"}).json()["id"]

        d1 = client.post(
            "/api/v1/documents",
            files={"file": ("vol1.pdf", _build_pdf("Carriageway Width: 7.0 m"), "application/pdf")},
            data={"document_type": "report"},
        ).json()["id"]
        d2 = client.post(
            "/api/v1/documents",
            files={"file": ("vol2.pdf", _build_pdf("Carriageway Width: 7.5 m"), "application/pdf")},
            data={"document_type": "schedule"},
        ).json()["id"]

        # Associate d1 with p1
        a1 = client.post(f"/api/v1/projects/{p1}/documents/{d1}")
        assert a1.status_code == 200
        assert a1.json()["associated"] is True

        # Duplicate association in same project -> 409
        dup = client.post(f"/api/v1/projects/{p1}/documents/{d1}")
        assert dup.status_code == 409

        # Associating d1 with another project while already assigned -> 409
        cross = client.post(f"/api/v1/projects/{p2}/documents/{d1}")
        assert cross.status_code == 409

        # List project docs
        p1_docs = client.get(f"/api/v1/projects/{p1}/documents").json()
        assert p1_docs["total_records"] == 1
        assert p1_docs["items"][0]["id"] == d1

        # Associate d2 with p1, then delete p1 -> d1 & d2 preserved & unassigned
        assert client.post(f"/api/v1/projects/{p1}/documents/{d2}").status_code == 200
        del_p1 = client.delete(f"/api/v1/projects/{p1}").json()
        assert del_p1["deleted"] is True
        assert del_p1["unassigned_documents"] == 2

        d1_detail = client.get(f"/api/v1/documents/{d1}")
        assert d1_detail.status_code == 200
        assert d1_detail.json()["project_id"] is None

        # Re-associate d1 to p2, delete d1 -> p2 still exists
        assert client.post(f"/api/v1/projects/{p2}/documents/{d1}").status_code == 200
        assert client.delete(f"/api/v1/documents/{d1}").status_code == 200
        p2_detail = client.get(f"/api/v1/projects/{p2}")
        assert p2_detail.status_code == 200
        assert p2_detail.json()["document_count"] == 0
    finally:
        get_settings.cache_clear()


def test_project_level_cross_document_validation_and_safety(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Project-scoped validation automatically compares project docs and rejects outside documents."""
    client, _ = _setup_client(tmp_path, monkeypatch)
    try:
        proj_id = client.post("/api/v1/projects", json={"name": "NH-16 Validation"}).json()["id"]
        other_proj_id = client.post("/api/v1/projects", json={"name": "Other Project"}).json()["id"]

        # Empty project validation -> 400
        empty_val = client.post(f"/api/v1/projects/{proj_id}/validate")
        assert empty_val.status_code == 400

        d1 = client.post(
            "/api/v1/documents",
            files={"file": ("dpr_main.pdf", _build_pdf("Carriageway Width: 7.0 m\nChainage: Km 0+000 to Km 10+000"), "application/pdf")},
            data={"document_type": "report"},
        ).json()["id"]
        d2 = client.post(
            "/api/v1/documents",
            files={"file": ("dpr_sched.pdf", _build_pdf("Carriageway Width: 7.5 m"), "application/pdf")},
            data={"document_type": "schedule"},
        ).json()["id"]
        d_outside = client.post(
            "/api/v1/documents",
            files={"file": ("outside.pdf", _build_pdf("Carriageway Width: 10.0 m"), "application/pdf")},
            data={"document_type": "other"},
        ).json()["id"]

        for did in (d1, d2, d_outside):
            assert client.post(f"/api/v1/documents/{did}/extract").status_code == 200

        assert client.post(f"/api/v1/projects/{proj_id}/documents/{d1}").status_code == 200
        assert client.post(f"/api/v1/projects/{proj_id}/documents/{d2}").status_code == 200
        assert client.post(f"/api/v1/projects/{other_proj_id}/documents/{d_outside}").status_code == 200

        # Project-level validation auto-includes d1 and d2 (and NOT d_outside)
        val_res = client.post(f"/api/v1/projects/{proj_id}/validate")
        assert val_res.status_code == 200
        val_data = val_res.json()
        assert set(val_data["compared_document_ids"]) == {d1, d2}

        # Geometry mismatch between d1 (7.0 m) and d2 (7.5 m) must be flagged with source_references from both docs
        results = client.get(
            f"/api/v1/documents/{d1}/validations?validation_category=geometry&rule_id=VAL-GEO-001"
        ).json()["items"]
        assert len(results) == 1
        assert results[0]["validation_status"] == "FAIL"
        ref_doc_ids = {r["document_id"] for r in results[0]["source_references"]}
        assert ref_doc_ids == {d1, d2}

        # Explicitly passing a document outside the project -> 400
        bad_scope = client.post(
            f"/api/v1/documents/{d1}/validate",
            json={"project_id": proj_id, "related_document_ids": [d_outside]},
        )
        assert bad_scope.status_code == 400
    finally:
        get_settings.cache_clear()
