"""Tests for /api/v1/health/ready readiness probe behavior across failure and ready states."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import Base, create_db_engine, get_db
from app.core.migrations import HEAD_REVISION
from app.main import create_app


def _make_settings(
    tmp_path: Path,
    db_url: str,
    *,
    app_env: str = "test",
    create_storage_dirs: bool = True,
) -> Settings:
    upload_dir = tmp_path / "uploads"
    temp_dir = tmp_path / "tmp"
    quarantine_dir = tmp_path / "quarantine"
    if create_storage_dirs:
        upload_dir.mkdir(parents=True, exist_ok=True)
        temp_dir.mkdir(parents=True, exist_ok=True)
        quarantine_dir.mkdir(parents=True, exist_ok=True)
    return Settings(
        app_env=app_env,
        database_url=db_url,
        upload_storage_dir=str(upload_dir),
        temp_upload_dir=str(temp_dir),
        storage_quarantine_dir=str(quarantine_dir),
        jwt_secret_key="test-secret-key-for-readiness-probe-validation-only",
        cors_origins="https://example.com",
        ocr_enabled=False,
        ai_provider_enabled=False,
    )


def _create_compatible_sqlite_db(db_path: Path, *, alembic_revision: str | None = None) -> str:
    db_url = f"sqlite:///{db_path.as_posix()}"
    engine = create_db_engine(db_url)
    try:
        Base.metadata.create_all(bind=engine)
        if alembic_revision is not None:
            with engine.begin() as conn:
                conn.execute(text("CREATE TABLE IF NOT EXISTS alembic_version (version_num VARCHAR(128) NOT NULL)"))
                conn.execute(text("DELETE FROM alembic_version"))
                conn.execute(
                    text("INSERT INTO alembic_version (version_num) VALUES (:rev)"),
                    {"rev": alembic_revision},
                )
    finally:
        engine.dispose()
    return db_url


def test_readiness_database_unavailable(tmp_path: Path) -> None:
    db_url = f"sqlite:///{(tmp_path / 'unused.db').as_posix()}"
    settings = _make_settings(tmp_path, db_url, app_env="production")
    app = create_app()

    class _FailingSession:
        def execute(self, *_args, **_kwargs):
            raise RuntimeError("database down")

    def _override_db():
        yield _FailingSession()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: settings
    client = TestClient(app)
    resp = client.get("/api/v1/health/ready")
    assert resp.status_code == 503
    body = resp.json()
    assert body["status"] == "not_ready"
    assert body["dependencies"]["database"] == "unavailable"
    assert body["dependencies"]["database_schema"] == "unknown"
    assert body["dependencies"]["migration"] == "unknown"


def test_readiness_database_schema_incompatible(tmp_path: Path) -> None:
    db_path = tmp_path / "empty.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    engine = create_db_engine(db_url)
    try:
        with engine.begin() as conn:
            conn.execute(text("CREATE TABLE legacy_only (id INTEGER PRIMARY KEY)"))
    finally:
        engine.dispose()

    settings = _make_settings(tmp_path, db_url, app_env="production")
    app = create_app()
    eng = create_db_engine(db_url)
    try:
        def _override_db():
            with Session(eng) as s:
                yield s

        app.dependency_overrides[get_db] = _override_db
        app.dependency_overrides[get_settings] = lambda: settings
        client = TestClient(app)
        resp = client.get("/api/v1/health/ready")
        assert resp.status_code == 503
        body = resp.json()
        assert body["status"] == "not_ready"
        assert body["dependencies"]["database"] == "connected"
        assert body["dependencies"]["database_schema"] == "incompatible"
        assert body["dependencies"]["migration"] == "pending_or_mismatch"
        assert any("alembic upgrade head" in w for w in body["warnings"])
    finally:
        eng.dispose()


def test_readiness_production_migration_behind_head(tmp_path: Path) -> None:
    db_url = _create_compatible_sqlite_db(
        tmp_path / "behind.db",
        alembic_revision="0009_phase_j_engineering_intelligence",
    )
    settings = _make_settings(tmp_path, db_url, app_env="production")
    app = create_app()
    eng = create_db_engine(db_url)
    try:
        def _override_db():
            with Session(eng) as s:
                yield s

        app.dependency_overrides[get_db] = _override_db
        app.dependency_overrides[get_settings] = lambda: settings
        client = TestClient(app)
        resp = client.get("/api/v1/health/ready")
        assert resp.status_code == 503
        body = resp.json()
        assert body["status"] == "not_ready"
        assert body["dependencies"]["database"] == "connected"
        assert body["dependencies"]["database_schema"] == "compatible"
        assert body["dependencies"]["migration"] == "pending_or_mismatch"
        assert body["dependencies"]["storage"] == "available"
        assert any("Alembic revision" in w for w in body["warnings"])
    finally:
        eng.dispose()


def test_readiness_storage_unavailable(tmp_path: Path) -> None:
    db_url = _create_compatible_sqlite_db(tmp_path / "ready_db.db", alembic_revision=HEAD_REVISION)
    blocking_file = tmp_path / "not_a_directory"
    blocking_file.write_text("occupied", encoding="utf-8")
    settings = _make_settings(tmp_path, db_url, app_env="production", create_storage_dirs=False)
    settings.upload_storage_dir = str(blocking_file)
    app = create_app()
    eng = create_db_engine(db_url)
    try:
        def _override_db():
            with Session(eng) as s:
                yield s

        app.dependency_overrides[get_db] = _override_db
        app.dependency_overrides[get_settings] = lambda: settings
        client = TestClient(app)
        resp = client.get("/api/v1/health/ready")
        assert resp.status_code == 503
        body = resp.json()
        assert body["status"] == "not_ready"
        assert body["dependencies"]["database"] == "connected"
        assert body["dependencies"]["database_schema"] == "compatible"
        assert body["dependencies"]["migration"] == "current"
        assert body["dependencies"]["storage"] == "unavailable"
    finally:
        eng.dispose()


def test_readiness_production_fully_ready_without_optional_capabilities(tmp_path: Path) -> None:
    db_url = _create_compatible_sqlite_db(tmp_path / "prod_ready.db", alembic_revision=HEAD_REVISION)
    settings = _make_settings(tmp_path, db_url, app_env="production", create_storage_dirs=True)
    app = create_app()
    eng = create_db_engine(db_url)
    try:
        def _override_db():
            with Session(eng) as s:
                yield s

        app.dependency_overrides[get_db] = _override_db
        app.dependency_overrides[get_settings] = lambda: settings
        client = TestClient(app)
        resp = client.get("/api/v1/health/ready")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ready"
        assert body["dependencies"]["process"] == "alive"
        assert body["dependencies"]["database"] == "connected"
        assert body["dependencies"]["database_schema"] == "compatible"
        assert body["dependencies"]["migration"] == "current"
        assert body["dependencies"]["storage"] == "available"
        assert body["optional_capabilities"]["ocr"] == "unavailable"
        assert body["optional_capabilities"]["ai_provider"] == "deterministic_fallback"
    finally:
        eng.dispose()


def test_readiness_compatible_non_production_database(tmp_path: Path) -> None:
    db_url = _create_compatible_sqlite_db(tmp_path / "dev_unmanaged.db", alembic_revision=None)
    settings = _make_settings(tmp_path, db_url, app_env="development", create_storage_dirs=True)
    app = create_app()
    eng = create_db_engine(db_url)
    try:
        def _override_db():
            with Session(eng) as s:
                yield s

        app.dependency_overrides[get_db] = _override_db
        app.dependency_overrides[get_settings] = lambda: settings
        client = TestClient(app)
        resp = client.get("/api/v1/health/ready")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ready"
        assert body["dependencies"]["database"] == "connected"
        assert body["dependencies"]["database_schema"] == "compatible"
        assert body["dependencies"]["migration"] == "unmanaged_compatible"
        assert body["dependencies"]["storage"] == "available"
    finally:
        eng.dispose()
