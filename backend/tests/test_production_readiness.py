"""Production readiness tests for CORS, DB config, health checks, and storage."""

from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from pydantic import ValidationError
import pymupdf
import pytest
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.database import create_db_engine, get_db, init_db
from app.main import create_app
from tests.auth_helpers import install_test_admin_auth


def _build_pdf_bytes(text_content: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((60, 72), text_content)
    data = doc.tobytes()
    doc.close()
    return data


def test_production_rejects_wildcard_cors() -> None:
    """Wildcard '*' CORS origin must be rejected when APP_ENV is production."""
    with pytest.raises(ValidationError, match="Wildcard '\\*' CORS origin"):
        Settings(
            app_env="production",
            cors_origins="*",
            jwt_secret_key="test-prod-jwt-secret-key-at-least-32-chars",
        )

    # Local dev still preserves explicit localhost defaults
    dev_settings = Settings(app_env="development", cors_origins="http://localhost:5173")
    assert dev_settings.cors_origin_list == ["http://localhost:5173"]


def test_cors_allowed_disallowed_and_exposed_content_disposition(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CORS allows configured origins, blocks unknown origins, and exposes Content-Disposition."""
    db_file = tmp_path / "cors_test.db"
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("JWT_SECRET_KEY", "test-prod-jwt-secret-key-at-least-32-chars")
    monkeypatch.setenv("CORS_ORIGINS", "https://dpr-frontend.vercel.app")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("UPLOAD_STORAGE_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("TEMP_UPLOAD_DIR", str(tmp_path / "tmp"))
    get_settings.cache_clear()

    try:
        monkeypatch.setenv("JWT_SECRET_KEY", "test-prod-jwt-secret-key-at-least-32-chars")
        get_settings.cache_clear()
        app = create_app()
        install_test_admin_auth(app)
        engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
        init_db(engine)
        SessionFactory = sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=Session)

        def override_get_db():
            db = SessionFactory()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db
        client = TestClient(app)

        # Preflight from allowed origin
        pre = client.options(
            "/api/v1/documents/123/reports/pdf",
            headers={
                "Origin": "https://dpr-frontend.vercel.app",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert pre.status_code == 200
        assert pre.headers.get("access-control-allow-origin") == "https://dpr-frontend.vercel.app"

        # Actual GET from allowed origin exposes Content-Disposition
        res_ok = client.get(
            "/api/v1/health",
            headers={"Origin": "https://dpr-frontend.vercel.app"},
        )
        assert res_ok.status_code == 200
        assert res_ok.headers.get("access-control-allow-origin") == "https://dpr-frontend.vercel.app"
        assert "content-disposition" in res_ok.headers.get("access-control-expose-headers", "").lower()

        # Unknown origin is not granted ACAO
        res_bad = client.get(
            "/api/v1/health",
            headers={"Origin": "https://evil.example.com"},
        )
        assert res_bad.headers.get("access-control-allow-origin") is None
    finally:
        get_settings.cache_clear()


def test_health_check_ok_and_db_failure_returns_503_without_secrets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Health check verifies SELECT 1 and returns sanitized 503 when DB is unavailable."""
    db_file = tmp_path / "health_test.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    get_settings.cache_clear()

    try:
        monkeypatch.setenv("JWT_SECRET_KEY", "test-prod-jwt-secret-key-at-least-32-chars")
        get_settings.cache_clear()
        app = create_app()
        install_test_admin_auth(app)
        engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
        init_db(engine)
        SessionFactory = sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=Session)

        def override_ok():
            db = SessionFactory()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_ok
        client = TestClient(app)
        ok_res = client.get("/api/v1/health")
        assert ok_res.status_code == 200
        assert ok_res.json()["status"] == "ok"
        assert ok_res.json()["database"] == "ok"

        class _BrokenSession:
            def execute(self, *_args, **_kwargs):
                raise OperationalError(
                    "SELECT 1",
                    {},
                    Exception("postgresql://secret_user:secret_pass@internal-db:5432/prod"),
                )

        def override_broken():
            yield _BrokenSession()

        app.dependency_overrides[get_db] = override_broken
        fail_res = client.get("/api/v1/health")
        assert fail_res.status_code == 503
        body = fail_res.json()
        assert body["status"] == "unhealthy"
        assert body["database"] == "unavailable"
        assert "secret_user" not in fail_res.text
        assert "secret_pass" not in fail_res.text
        assert "internal-db" not in fail_res.text
    finally:
        get_settings.cache_clear()


def test_database_url_resolution_and_postgres_pooling_args() -> None:
    """postgres:// normalizes to postgresql+psycopg:// and non-SQLite uses pool/timeout args without check_same_thread."""
    pg_settings = Settings(
        database_url="postgres://user:pass@db.example.com:5432/nhai",
        db_pool_size=8,
        db_max_overflow=12,
        db_pool_pre_ping=True,
    )
    assert pg_settings.resolved_database_url == "postgresql+psycopg://user:pass@db.example.com:5432/nhai"
    assert pg_settings.uses_local_sqlite is False

    with patch("app.core.database.create_engine") as mock_create_engine:
        create_db_engine(
            pg_settings.resolved_database_url,
            pool_size=pg_settings.db_pool_size,
            max_overflow=pg_settings.db_max_overflow,
            pool_pre_ping=pg_settings.db_pool_pre_ping,
        )
        mock_create_engine.assert_called_once_with(
            "postgresql+psycopg://user:pass@db.example.com:5432/nhai",
            pool_size=8,
            max_overflow=12,
            pool_timeout=30,
            pool_recycle=1800,
            pool_pre_ping=True,
            connect_args={"connect_timeout": 10},
            echo=False,
            future=True,
        )


def test_custom_storage_dirs_and_report_download_headers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Configured storage directories store UUID PDFs and report downloads expose Content-Disposition."""
    db_file = tmp_path / "storage_test.db"
    upload_dir = tmp_path / "persistent_uploads"
    temp_dir = tmp_path / "temp_uploads"

    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("CORS_ORIGINS", "https://dpr.example.com")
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

    def override_settings():
        return Settings(
            app_env="production",
            cors_origins="https://dpr.example.com",
            database_url=f"sqlite:///{db_file.as_posix()}",
            upload_storage_dir=str(upload_dir),
            temp_upload_dir=str(temp_dir),
            ocr_enabled=False,
            jwt_secret_key="test-prod-jwt-secret-key-at-least-32-chars",
        )

    try:
        monkeypatch.setenv("JWT_SECRET_KEY", "test-prod-jwt-secret-key-at-least-32-chars")
        get_settings.cache_clear()
        app = create_app()
        install_test_admin_auth(app)
        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_settings] = override_settings
        client = TestClient(app)

        pdf_bytes = _build_pdf_bytes("Project Name: NH-48\nChainage: Km 0+000 to Km 5+000")
        up = client.post(
            "/api/v1/documents",
            files={"file": ("nh48_volume1.pdf", pdf_bytes, "application/pdf")},
            data={"document_type": "report"},
        )
        assert up.status_code == 201
        doc_id = up.json()["id"]
        assert (upload_dir / f"{doc_id}.pdf").is_file()
        assert list(temp_dir.glob("*")) == []

        rep = client.get(
            f"/api/v1/documents/{doc_id}/reports/pdf",
            headers={"Origin": "https://dpr.example.com"},
        )
        assert rep.status_code == 200
        assert rep.headers.get("access-control-allow-origin") == "https://dpr.example.com"
        assert "content-disposition" in rep.headers.get("access-control-expose-headers", "").lower()
        assert "nh48_volume1_review_report.pdf" in rep.headers.get("content-disposition", "")
    finally:
        get_settings.cache_clear()


def test_cors_normalizes_trailing_slashes_and_permits_vercel_production_origin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Trailing slashes in CORS_ORIGINS must normalize so exact Vercel origins match."""
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("JWT_SECRET_KEY", "test-prod-jwt-secret-key-at-least-32-chars")
    monkeypatch.setenv(
        "CORS_ORIGINS",
        "https://highwayauthority.vercel.app/, https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app",
    )
    get_settings.cache_clear()
    try:
        app = create_app()
        client = TestClient(app)

        pre = client.options(
            "/api/v1/health",
            headers={
                "Origin": "https://highwayauthority.vercel.app",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert pre.status_code == 200
        assert pre.headers.get("access-control-allow-origin") == "https://highwayauthority.vercel.app"

        blocked = client.options(
            "/api/v1/health",
            headers={
                "Origin": "https://untrusted-site.example.com",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert blocked.status_code == 400
        assert blocked.headers.get("access-control-allow-origin") is None
    finally:
        get_settings.cache_clear()
