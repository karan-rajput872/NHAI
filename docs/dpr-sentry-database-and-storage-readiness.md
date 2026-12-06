# DPR SENTRY — Database and Storage Readiness
- **Alembic Head:** `0010_phase_n_full_authentication (head)` (additive migration on top of `0009_phase_j_engineering_intelligence`).
- **PostgreSQL Verification:** `tests/test_phase_e_postgres_integration.py` skipped locally (`TEST_POSTGRES_URL` unset). Live Render PostgreSQL revision could not be inspected directly without dashboard/DB access (`BLOCKED`).
- **Backup (`backend/app/core/db_backup.py`):** Supports online SQLite backups only; raises `UnsupportedDatabaseBackupError` for PostgreSQL (requires operator `pg_dump --format=custom` / `pg_restore`), and uploaded PDFs are not included in DB backups.
- **Persistent Disk & OCR:** No `render.yaml` in repo (Render Persistent Disk unverified -> `BLOCKED`); `backend/Dockerfile` (`python:3.11-slim`) does not install `tesseract-ocr`, so scanned-PDF OCR is unavailable in the container image unless `tesseract-ocr` is added.
