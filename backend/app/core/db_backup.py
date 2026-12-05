"""Safe, operator-controlled database backup and restore utilities (Phase K)."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import uuid

from sqlalchemy.engine import make_url

from app.core.migrations import HEAD_REVISION


class BackupError(RuntimeError):
    """Raised when a backup or restore operation cannot safely proceed."""


class UnsupportedDatabaseBackupError(BackupError):
    """Raised for database backends requiring external operator tools (e.g. pg_dump)."""


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sqlite_path_from_url(database_url: str) -> Path:
    parsed = make_url(database_url)
    driver = (parsed.drivername or "").lower()
    if driver.startswith("postgresql"):
        raise UnsupportedDatabaseBackupError(
            "Online Python-level file backup is only supported for SQLite. "
            "For PostgreSQL, use operator-controlled 'pg_dump --format=custom --file=<backup>.dump <db>' "
            "and 'pg_restore --clean --if-exists --dbname=<db> <backup>.dump'."
        )
    if not (driver == "sqlite" or driver.startswith("sqlite+")):
        raise UnsupportedDatabaseBackupError(f"Unsupported database dialect for backup: {driver}")
    if not parsed.database or parsed.database == ":memory:":
        raise BackupError("Cannot back up or restore an in-memory SQLite database.")
    return Path(parsed.database).resolve()


def _inspect_sqlite_schema(db_path: Path) -> str | None:
    conn = sqlite3.connect(str(db_path))
    try:
        integrity = conn.execute("PRAGMA integrity_check").fetchone()
        if not integrity or integrity[0] != "ok":
            raise BackupError(f"SQLite integrity check failed for {db_path.name}.")
        has_alembic = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='alembic_version'"
        ).fetchone()
        if not has_alembic:
            return None
        row = conn.execute("SELECT version_num FROM alembic_version LIMIT 1").fetchone()
        return str(row[0]) if row else None
    finally:
        conn.close()


def create_sqlite_backup(
    database_url: str,
    backup_dir: Path,
) -> dict:
    """Create a collision-safe SQLite backup with verified integrity and metadata."""
    source_path = _sqlite_path_from_url(database_url)
    if not source_path.exists():
        raise BackupError(f"Source database file does not exist: {source_path.name}")

    backup_dir = Path(backup_dir).resolve()
    backup_dir.mkdir(parents=True, exist_ok=True)

    now = datetime.now(timezone.utc)
    stamp = now.strftime("%Y%m%dT%H%M%SZ")
    unique = uuid.uuid4().hex[:8]
    backup_file = backup_dir / f"dpr-backup-{stamp}-{unique}.db"
    meta_file = backup_dir / f"dpr-backup-{stamp}-{unique}.meta.json"

    if backup_file.exists() or meta_file.exists():
        raise BackupError("Collision detected for backup filename; aborting without overwrite.")

    # Use SQLite online backup API for transactional consistency
    src_conn = sqlite3.connect(str(source_path))
    dst_conn = sqlite3.connect(str(backup_file))
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    schema_rev = _inspect_sqlite_schema(backup_file)
    checksum = _sha256_file(backup_file)
    metadata = {
        "timestamp": now.isoformat(),
        "database_type": "sqlite",
        "schema_revision": schema_rev,
        "expected_head_revision": HEAD_REVISION,
        "backup_filename": backup_file.name,
        "size_bytes": backup_file.stat().st_size,
        "sha256": checksum,
    }
    meta_file.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    return {
        "status": "success",
        "backup_path": str(backup_file),
        "metadata_path": str(meta_file),
        "metadata": metadata,
    }


def restore_sqlite_backup(
    backup_path: Path,
    target_database_url: str,
    *,
    confirm: bool = False,
    expected_revision: str | None = HEAD_REVISION,
) -> dict:
    """Validate and restore a SQLite backup to a target database without destroying it on failure."""
    if not confirm:
        raise BackupError("Restore requires explicit operator confirmation (confirm=True).")

    backup_path = Path(backup_path).resolve()
    if not backup_path.exists() or not backup_path.is_file():
        raise BackupError("Backup file does not exist.")

    meta_path = backup_path.with_suffix(".meta.json")
    if not meta_path.exists():
        raise BackupError("Backup metadata file (.meta.json) is missing; refusing unverified restore.")

    try:
        metadata = json.loads(meta_path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise BackupError("Invalid backup metadata JSON.") from exc

    actual_sha = _sha256_file(backup_path)
    if metadata.get("sha256") != actual_sha:
        raise BackupError("Backup checksum mismatch; file may be corrupted or tampered with.")

    schema_rev = _inspect_sqlite_schema(backup_path)
    if expected_revision and schema_rev != expected_revision:
        raise BackupError(
            f"Incompatible schema revision '{schema_rev}' (expected '{expected_revision}')."
        )

    target_path = _sqlite_path_from_url(target_database_url)
    target_path.parent.mkdir(parents=True, exist_ok=True)

    staging_path = target_path.with_name(f".restore-staging-{uuid.uuid4().hex[:8]}.db")
    rollback_path = target_path.with_name(f".pre-restore-{uuid.uuid4().hex[:8]}.db")
    try:
        shutil.copy2(backup_path, staging_path)
        _inspect_sqlite_schema(staging_path)
        if target_path.exists():
            shutil.copy2(target_path, rollback_path)
        staging_path.replace(target_path)
        post_rev = _inspect_sqlite_schema(target_path)
    except Exception as exc:
        if rollback_path.exists():
            rollback_path.replace(target_path)
        if staging_path.exists():
            staging_path.unlink(missing_ok=True)
        raise BackupError("Restore failed; existing target database preserved.") from exc
    finally:
        if rollback_path.exists():
            rollback_path.unlink(missing_ok=True)
        if staging_path.exists():
            staging_path.unlink(missing_ok=True)

    return {
        "status": "restored",
        "target_path": str(target_path),
        "schema_revision": post_rev,
        "sha256": actual_sha,
    }
