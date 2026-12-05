# Phase K — Backup & Recovery Runbook

## 1. Local SQLite Development Backup & Restore
- **Create backup (non-destructive, collision-safe):**
  ```python
  from pathlib import Path
  from app.core.config import get_settings
  from app.core.db_backup import create_sqlite_backup

  result = create_sqlite_backup(get_settings().resolved_database_url, Path("backups"))
  ```
  Produces `dpr-backup-<UTC>-<id>.db` + `.meta.json` (timestamp, `sqlite`, `alembic_version`, SHA-256).
- **Restore to an isolated target or after explicit operator confirmation:**
  ```python
  from pathlib import Path
  from app.core.db_backup import restore_sqlite_backup

  restore_sqlite_backup(
      Path("backups/dpr-backup-....db"),
      "sqlite:///./data/dpr_intelligence_restored.db",
      confirm=True,
  )
  ```
  Verifies `.meta.json`, SHA-256 checksum, `PRAGMA integrity_check == 'ok'`, and `alembic_version` before atomic replacement; preserves existing target on failure.

## 2. Hosted PostgreSQL Backup & Restore (Operator-Controlled)
- **Backup (never exposes password in repo):**
  ```bash
  PGPASSWORD="$DB_PASSWORD" pg_dump --format=custom --no-owner --no-acl --host="$DB_HOST" --username="$DB_USER" --dbname="$DB_NAME" --file="dpr-pg-$(date -u +%Y%m%dT%H%M%SZ).dump"
  ```
- **Verify backup archive before restore:**
  ```bash
  pg_restore --list dpr-pg-<timestamp>.dump > /dev/null
  ```
- **Restore to an isolated staging database first, then verify `alembic current` and row counts:**
  ```bash
  PGPASSWORD="$DB_PASSWORD" pg_restore --clean --if-exists --no-owner --no-acl --host="$TARGET_HOST" --username="$DB_USER" --dbname="$TARGET_DB" dpr-pg-<timestamp>.dump
  ```
- **Note:** `create_sqlite_backup()` raises `UnsupportedDatabaseBackupError` for PostgreSQL URLs to prevent unsafe file-level copying. Live PostgreSQL restore was not runtime-tested on this host (`POSTGRESQL_RUNTIME_VERIFICATION_BLOCKED`).
