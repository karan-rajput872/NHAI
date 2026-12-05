"""P0 hardening regression tests: bounded upload, MIME normalization, threadpool offloading, and config."""

from pathlib import Path
from fastapi.testclient import TestClient
import pymupdf
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

import app.api.routes.documents as documents_route
from app.core.config import BACKEND_ROOT, ENV_FILE_PATH, Settings, get_settings
from app.core.database import create_db_engine, get_db, init_db
from app.main import create_app
from tests.auth_helpers import install_test_admin_auth


def _build_pdf(text_content: str, encrypt_password: str | None = None) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 60), text_content)
    if encrypt_password:
        data = doc.tobytes(
            encryption=pymupdf.PDF_ENCRYPT_AES_256,
            owner_pw=encrypt_password,
            user_pw=encrypt_password,
        )
    else:
        data = doc.tobytes()
    doc.close()
    return data


def _make_test_client(tmp_path: Path, max_mb: int = 1):
    db_path = tmp_path / "p0_test.db"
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
            max_upload_size_mb=max_mb,
        )

    app = create_app()
    install_test_admin_auth(app)
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = override_get_settings
    client = TestClient(app)
    return client, engine, SessionFactory, upload_dir, temp_dir


def test_p0_upload_validation_mime_encrypted_and_cleanup(tmp_path: Path) -> None:
    client, engine, SessionFactory, upload_dir, temp_dir = _make_test_client(tmp_path, max_mb=1)
    try:
        valid_pdf = _build_pdf("NHAI P0 Hardening Test PDF")

        # 1. Valid PDF with MIME parameter charset=utf-8
        res_ok = client.post(
            "/api/v1/documents",
            files={"file": ("valid_charset.pdf", valid_pdf, "application/pdf; charset=utf-8")},
            data={"document_type": "report"},
        )
        assert res_ok.status_code == 201
        assert res_ok.json()["original_filename"] == "valid_charset.pdf"

        # Verify /process also accepts MIME with charset parameter
        res_proc = client.post(
            "/api/v1/documents/process",
            files={"file": ("valid_charset.pdf", valid_pdf, "application/pdf; charset=utf-8")},
        )
        assert res_proc.status_code == 200
        assert "NHAI P0 Hardening Test PDF" in res_proc.json()["pages"][0]["text"]

        # 2. Incorrect MIME type (with parameter) -> 400
        res_bad_mime = client.post(
            "/api/v1/documents",
            files={"file": ("bad_mime.pdf", valid_pdf, "text/plain; charset=utf-8")},
        )
        assert res_bad_mime.status_code == 400

        # 3. Incorrect extension -> 400
        res_bad_ext = client.post(
            "/api/v1/documents",
            files={"file": ("notes.txt", valid_pdf, "application/pdf")},
        )
        assert res_bad_ext.status_code == 400

        # 4. Invalid PDF signature -> 400
        res_bad_sig = client.post(
            "/api/v1/documents",
            files={"file": ("fake.pdf", b"NOT-A-PDF-HEADER", "application/pdf")},
        )
        assert res_bad_sig.status_code == 400

        # 5. Corrupted PDF -> 422
        res_corrupt = client.post(
            "/api/v1/documents",
            files={"file": ("corrupt.pdf", b"%PDF-1.4\n%%corrupted", "application/pdf")},
        )
        assert res_corrupt.status_code == 422

        # 6. Encrypted PDF -> 400
        encrypted_pdf = _build_pdf("Secret", encrypt_password="nhai-password")
        res_enc = client.post(
            "/api/v1/documents",
            files={"file": ("encrypted.pdf", encrypted_pdf, "application/pdf")},
        )
        assert res_enc.status_code == 400
        assert "encrypted" in res_enc.json()["detail"].lower()

        # 7. Empty PDF -> 400
        res_empty = client.post(
            "/api/v1/documents",
            files={"file": ("empty.pdf", b"", "application/pdf")},
        )
        assert res_empty.status_code == 400

        # 8. Oversized PDF (>1 MB) -> 413
        oversized = b"%PDF-1.4\n" + (b"A" * (1024 * 1024 + 128))
        res_big = client.post(
            "/api/v1/documents",
            files={"file": ("oversized.pdf", oversized, "application/pdf")},
        )
        assert res_big.status_code == 413

        # Verify temp_dir is completely clean and only the 1 valid document exists in DB & storage
        assert list(temp_dir.glob("*")) == []
        assert len(list(upload_dir.glob("*.pdf"))) == 1
        with SessionFactory() as db:
            count = db.execute(text("SELECT COUNT(*) FROM documents")).scalar_one()
            assert count == 1
    finally:
        engine.dispose()


def test_p0_threadpool_offloading_used_for_pdf_routes(tmp_path: Path, monkeypatch) -> None:
    client, engine, _, _, _ = _make_test_client(tmp_path, max_mb=1)
    called_targets: list[str] = []
    real_run_in_threadpool = documents_route.run_in_threadpool

    async def spy_run_in_threadpool(func, *args, **kwargs):
        called_targets.append(func.__name__)
        return await real_run_in_threadpool(func, *args, **kwargs)

    monkeypatch.setattr(documents_route, "run_in_threadpool", spy_run_in_threadpool)

    try:
        pdf_bytes = _build_pdf("Threadpool offload verification")
        r1 = client.post(
            "/api/v1/documents",
            files={"file": ("tp1.pdf", pdf_bytes, "application/pdf")},
        )
        assert r1.status_code == 201

        r2 = client.post(
            "/api/v1/documents/process",
            files={"file": ("tp2.pdf", pdf_bytes, "application/pdf")},
        )
        assert r2.status_code == 200
        assert "Threadpool offload verification" in r2.json()["pages"][0]["text"]

        assert "ingest_and_process_from_path" in called_targets
        assert "extract_pdf_text_from_path" in called_targets
    finally:
        engine.dispose()


def test_p0_config_env_file_stability_and_env_precedence(tmp_path: Path, monkeypatch) -> None:
    # Verify Settings anchors .env to BACKEND_ROOT rather than CWD
    assert Path(ENV_FILE_PATH) == BACKEND_ROOT / ".env"
    assert Settings.model_config.get("env_file") == str(ENV_FILE_PATH)

    # Simulate loading from a custom .env file regardless of CWD
    fake_env = tmp_path / ".env"
    fake_env.write_text("MAX_UPLOAD_SIZE_MB=12\nAPP_ENV=staging\n", encoding="utf-8")

    monkeypatch.chdir(tmp_path)
    s_from_file = Settings(_env_file=str(fake_env))
    assert s_from_file.max_upload_size_mb == 12
    assert s_from_file.app_env == "staging"

    # Explicit environment variable must override .env file value
    monkeypatch.setenv("MAX_UPLOAD_SIZE_MB", "42")
    s_override = Settings(_env_file=str(fake_env))
    assert s_override.max_upload_size_mb == 42
