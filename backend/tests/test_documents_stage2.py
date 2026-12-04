"""Stage 2 integration tests for persistent upload, listing, inspection, deletion, and storage security."""

from pathlib import Path
from fastapi.testclient import TestClient
import pymupdf
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import create_db_engine, get_db, init_db
from app.main import create_app
from tests.auth_helpers import install_test_admin_auth
from app.services.storage_service import delete_stored_file, resolve_safe_storage_path


def _build_pdf_with_table(text: str, rows: list[list[str]] | None = None) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 50), text)
    if rows:
        x0, y0, col_w, row_h = 50.0, 80.0, 130.0, 26.0
        num_rows = len(rows)
        num_cols = len(rows[0])
        for r in range(num_rows + 1):
            y = y0 + r * row_h
            page.draw_line((x0, y), (x0 + num_cols * col_w, y))
        for c in range(num_cols + 1):
            x = x0 + c * col_w
            page.draw_line((x, y0), (x, y0 + num_rows * row_h))
        for r_idx, row in enumerate(rows):
            for c_idx, cell in enumerate(row):
                page.insert_text((x0 + c_idx * col_w + 5, y0 + r_idx * row_h + 16), cell, fontsize=9)
    data = doc.tobytes()
    doc.close()
    return data


def _create_isolated_client(tmp_path: Path):
    db_path = tmp_path / "stage2_test.db"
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
            max_upload_size_mb=1,
        )

    app = create_app()
    install_test_admin_auth(app)
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = override_get_settings
    client = TestClient(app)
    return client, engine, upload_dir


def test_stage2_full_document_lifecycle_and_reload_persistence(tmp_path: Path) -> None:
    client, engine, upload_dir = _create_isolated_client(tmp_path)
    try:
        pdf_bytes = _build_pdf_with_table(
            "NHAI DPR Volume I - Pavement Design",
            rows=[["Section", "Length"], ["Km 0-10", "10.0 km"]],
        )

        # 1. Upload document
        upload_res = client.post(
            "/api/v1/documents",
            files={"file": ("dpr_vol1.pdf", pdf_bytes, "application/pdf")},
            data={"document_type": "report"},
        )
        assert upload_res.status_code == 201
        uploaded = upload_res.json()
        doc_id = uploaded["id"]
        assert uploaded["original_filename"] == "dpr_vol1.pdf"
        assert uploaded["document_type"] == "report"
        assert uploaded["page_count"] == 1
        assert uploaded["table_count"] == 1
        assert uploaded["status"] == "completed"
        assert (upload_dir / f"{doc_id}.pdf").exists()

        # 2. Duplicate original filename is allowed and gets a distinct UUID
        dup_res = client.post(
            "/api/v1/documents",
            files={"file": ("dpr_vol1.pdf", pdf_bytes, "application/pdf")},
            data={"document_type": "boq"},
        )
        assert dup_res.status_code == 201
        dup_id = dup_res.json()["id"]
        assert dup_id != doc_id

        # 3. Simulate application reload with a brand-new TestClient & engine
        engine.dispose()
        client2, engine2, _ = _create_isolated_client(tmp_path)
        try:
            # List, search, filter, and paginate across reload
            list_res = client2.get("/api/v1/documents?page=1&page_size=1&document_type=report&status=completed")
            assert list_res.status_code == 200
            list_data = list_res.json()
            assert list_data["total_records"] == 1
            assert list_data["items"][0]["id"] == doc_id

            page2_res = client2.get("/api/v1/documents?page=2&page_size=1")
            assert page2_res.status_code == 200
            assert page2_res.json()["total_records"] == 2
            assert len(page2_res.json()["items"]) == 1

            search_res = client2.get("/api/v1/documents?search=dpr_vol1")
            assert search_res.status_code == 200
            assert search_res.json()["total_records"] == 2

            # Document detail & status
            detail_res = client2.get(f"/api/v1/documents/{doc_id}")
            assert detail_res.status_code == 200
            assert detail_res.json()["extraction_summary"]["total_tables_found"] == 1

            status_res = client2.get(f"/api/v1/documents/{doc_id}/status")
            assert status_res.status_code == 200
            assert status_res.json()["extracted_page_count"] == 1

            # Pages & individual page text
            pages_res = client2.get(f"/api/v1/documents/{doc_id}/pages")
            assert pages_res.status_code == 200
            assert pages_res.json()["total_records"] == 1

            page_res = client2.get(f"/api/v1/documents/{doc_id}/pages/1")
            assert page_res.status_code == 200
            assert "Pavement Design" in page_res.json()["extracted_text"]

            # Tables & page filter
            tables_res = client2.get(f"/api/v1/documents/{doc_id}/tables?page_number=1")
            assert tables_res.status_code == 200
            assert tables_res.json()["total_tables"] == 1
            assert tables_res.json()["items"][0]["table_data"]["raw_rows"][1][1] == "10.0 km"

            # Delete doc_id removes ONLY doc_id.pdf and leaves dup_id.pdf intact
            del_res = client2.delete(f"/api/v1/documents/{doc_id}")
            assert del_res.status_code == 200
            assert del_res.json()["deleted"] is True
            assert not (upload_dir / f"{doc_id}.pdf").exists()
            assert (upload_dir / f"{dup_id}.pdf").exists()
            assert client2.get(f"/api/v1/documents/{doc_id}").status_code == 404
        finally:
            engine2.dispose()
    finally:
        engine.dispose()


def test_stage2_validation_and_error_responses(tmp_path: Path) -> None:
    client, engine, upload_dir = _create_isolated_client(tmp_path)
    try:
        # Invalid UUID -> 400
        assert client.get("/api/v1/documents/not-a-uuid").status_code == 400
        assert client.delete("/api/v1/documents/not-a-uuid").status_code == 400

        # Nonexistent valid UUID -> 404
        missing_id = "00000000-0000-0000-0000-000000000000"
        assert client.get(f"/api/v1/documents/{missing_id}").status_code == 404
        assert client.delete(f"/api/v1/documents/{missing_id}").status_code == 404

        # Invalid document_type -> 422
        pdf_bytes = _build_pdf_with_table("Valid text")
        bad_type = client.post(
            "/api/v1/documents",
            files={"file": ("doc.pdf", pdf_bytes, "application/pdf")},
            data={"document_type": "invalid_category"},
        )
        assert bad_type.status_code == 422

        # Corrupted PDF -> 422 and no orphaned file left in upload_dir
        corrupt = client.post(
            "/api/v1/documents",
            files={"file": ("bad.pdf", b"%PDF-1.4\nbad", "application/pdf")},
        )
        assert corrupt.status_code == 422
        assert list(upload_dir.glob("*")) == []

        # Path traversal filename sanitized safely & invalid page numbers rejected
        trav = client.post(
            "/api/v1/documents",
            files={"file": ("../../secret.pdf", pdf_bytes, "application/pdf")},
        )
        assert trav.status_code == 201
        doc_id = trav.json()["id"]
        assert trav.json()["original_filename"] == "secret.pdf"
        assert client.get(f"/api/v1/documents/{doc_id}/pages/0").status_code == 400
        assert client.get(f"/api/v1/documents/{doc_id}/pages/-1").status_code == 400
        assert client.get(f"/api/v1/documents/{doc_id}/pages/999").status_code == 404
    finally:
        engine.dispose()


def test_storage_path_traversal_guard(tmp_path: Path) -> None:
    storage_dir = tmp_path / "storage"
    storage_dir.mkdir()
    outside_file = tmp_path / "outside.pdf"
    outside_file.write_bytes(b"keep-me")

    try:
        resolve_safe_storage_path(storage_dir, "../outside.pdf")
        raise AssertionError("Expected StorageError for path traversal")
    except Exception as exc:
        assert "Invalid internal storage filename" in str(exc)

    deleted, err = delete_stored_file(storage_dir, "../outside.pdf")
    assert deleted is False
    assert err is not None
    assert outside_file.exists()
