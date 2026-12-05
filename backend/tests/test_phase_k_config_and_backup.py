"""Phase K tests for production configuration validation and safe SQLite backup/restore."""

import json
from pathlib import Path
import sqlite3
from alembic import command
from alembic.config import Config
import pytest
from pydantic import ValidationError

from app.core.config import BACKEND_ROOT, Settings
from app.core.config_check import validate_configuration
from app.core.db_backup import (
    BackupError,
    UnsupportedDatabaseBackupError,
    create_sqlite_backup,
    restore_sqlite_backup,
)
from app.core.migrations import HEAD_REVISION


def _alembic_cfg(db_url: str) -> Config:
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


def test_production_config_rejects_insecure_defaults_and_masks_secrets() -> None:
    # Weak JWT secret in production -> ValidationError
    with pytest.raises(ValidationError):
        Settings(app_env="production", jwt_secret_key="changeme")

    # Wildcard CORS in production -> ValidationError
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            jwt_secret_key="a" * 40,
            cors_origins="*",
        )

    # SQLite rejected when require_postgres_in_production=True
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            jwt_secret_key="a" * 40,
            database_url="sqlite:///./data/test.db",
            require_postgres_in_production=True,
        )

    # AI enabled without key in production -> ValidationError
    with pytest.raises(ValidationError):
        Settings(
            app_env="production",
            jwt_secret_key="a" * 40,
            ai_provider_enabled=True,
            ai_api_key="",
        )

    # Valid production config masks secrets in validate_configuration()
    secret_val = "super-secret-production-jwt-key-1234567890"
    api_key_val = "sk-test-secret-api-key-9999"
    valid = Settings(
        app_env="production",
        jwt_secret_key=secret_val,
        ai_provider_enabled=True,
        ai_api_key=api_key_val,
        cors_origins="https://dpr.nhai.gov.in",
    )
    report = validate_configuration(valid)
    assert report["valid"] is True
    serialized = json.dumps(report)
    assert secret_val not in serialized
    assert api_key_val not in serialized
    assert report["summary"]["jwt_secret_key"].startswith("***")


def test_sqlite_backup_and_restore_safety(tmp_path: Path) -> None:
    src_db = tmp_path / "source.db"
    src_url = f"sqlite:///{src_db.as_posix()}"
    command.upgrade(_alembic_cfg(src_url), "head")

    conn = sqlite3.connect(str(src_db))
    conn.execute(
        "INSERT INTO users (id, email, hashed_password, full_name, role, is_active, created_at, updated_at) "
        "VALUES ('u-k', 'k@nhai.gov.in', 'h', 'User K', 'ADMIN', 1, '2026-01-01', '2026-01-01')"
    )
    conn.commit()
    conn.close()

    backup_dir = tmp_path / "backups"
    res = create_sqlite_backup(src_url, backup_dir)
    assert res["status"] == "success"
    backup_file = Path(res["backup_path"])
    meta_file = Path(res["metadata_path"])
    assert backup_file.exists()
    assert meta_file.exists()
    assert res["metadata"]["schema_revision"] == HEAD_REVISION

    # Confirm=False must refuse
    target_db = tmp_path / "target.db"
    target_url = f"sqlite:///{target_db.as_posix()}"
    with pytest.raises(BackupError):
        restore_sqlite_backup(backup_file, target_url, confirm=False)

    # Incompatible schema revision must refuse
    with pytest.raises(BackupError):
        restore_sqlite_backup(backup_file, target_url, confirm=True, expected_revision="0001_wrong")

    # Valid restore succeeds and preserves user record
    restored = restore_sqlite_backup(backup_file, target_url, confirm=True)
    assert restored["status"] == "restored"
    t_conn = sqlite3.connect(str(target_db))
    row = t_conn.execute("SELECT email FROM users WHERE id='u-k'").fetchone()
    t_conn.close()
    assert row == ("k@nhai.gov.in",)

    # Tampered backup checksum must fail without destroying existing target
    backup_file.write_bytes(b"corrupted-bytes")
    with pytest.raises(BackupError):
        restore_sqlite_backup(backup_file, target_url, confirm=True)
    t_conn2 = sqlite3.connect(str(target_db))
    assert t_conn2.execute("SELECT email FROM users WHERE id='u-k'").fetchone() == ("k@nhai.gov.in",)
    t_conn2.close()

    # PostgreSQL backup raises explicit UnsupportedDatabaseBackupError
    with pytest.raises(UnsupportedDatabaseBackupError):
        create_sqlite_backup("postgresql+psycopg://user:pass@localhost:5432/db", backup_dir)
