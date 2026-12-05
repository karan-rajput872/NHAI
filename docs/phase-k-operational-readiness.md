# Phase K — Operational Readiness

## 1. Health & Readiness Semantics
- `GET /api/v1/health`: Core DB probe (`SELECT 1`); returns `200` or `503`.
- `GET /api/v1/health/live`: Process liveness probe (`200` `"alive"`).
- `GET /api/v1/health/ready`: Readiness probe checking DB connectivity and storage directory availability (`503` if DB/storage unavailable). Optional capabilities (`ocr`, `ai_provider`) are reported without blocking readiness.
- `GET /api/v1/admin/diagnostics`: ADMIN-only operational snapshot (dialect, migration revision vs `HEAD_REVISION`, quarantine count, OCR availability, AI mode).

## 2. Storage Operational Reliability
- `backend/app/services/storage_journal.py` provides durable pre-operation quarantine intent journaling (`INTENT_QUARANTINE` -> `RECOVERED` / `ORPHAN_CONFIRMED`) and cross-process file lock markers (`.locks/*.lock` with PID + TTL).
- Deterministic failure-injection verified that quarantine purge failure preserves `StorageQuarantineItemRecord.state == "QUARANTINED"` and logs a `FAILED` audit record.

## 3. Backup & Recovery
- `backend/app/core/db_backup.py` provides collision-safe SQLite backups with SHA-256 + `alembic_version` metadata and atomic staging/rollback during restore (`confirm=True` required).
- PostgreSQL backups use operator-controlled `pg_dump` / `pg_restore` (documented in `UnsupportedDatabaseBackupError`).
