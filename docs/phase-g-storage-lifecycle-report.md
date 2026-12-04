# Phase G — Storage Lifecycle Management, Integrity Auditing, Quarantine & Recovery

**Status:** Complete & Verified (Gates 1–6)  
**Alembic Head:** `0006_phase_g_storage_audit`  
**Regression Result:** `115 passed, 2 skipped, 0 failed, 1 warning in 44.14s`

---

## 1. Executive Summary

Phase G hardens private PDF storage lifecycle management, adds read-only DB-to-disk integrity reconciliation, introduces recoverable quarantine-staged deletion, and exposes `ADMIN`-only lifecycle management endpoints backed by persistent audit and quarantine tables (`storage_cleanup_audits`, `storage_quarantine_items`).

The two skipped tests in the regression suite remain the pre-existing external environment prerequisites (`tesseract.exe` in `tests/test_ocr.py` and `TEST_POSTGRES_URL` in `tests/test_phase_e_postgres_integration.py`).

---

## 2. Implemented Architecture (Gates 1–5)

### Gate 1 — Storage Architecture Audit
- Documented in [`docs/phase-g-storage-audit.md`](../docs/phase-g-storage-audit.md).

### Gate 2 — Configuration & Read-Only Integrity Scanner
- [`backend/app/core/config.py`](../backend/app/core/config.py) & [`backend/.env.example`](../backend/.env.example):
  - Added `storage_quarantine_dir`, `storage_orphan_grace_period_hours` (default `72`), `storage_quarantine_retention_days` (default `30`), `storage_cleanup_enabled` (default `False`), `storage_max_audit_items` (default `500`), and `resolved_quarantine_dir`.
- [`backend/app/services/storage_integrity_service.py`](../backend/app/services/storage_integrity_service.py):
  - Read-only scanner (`audit_storage_integrity`) classifying DB and disk entries into `HEALTHY`, `MISSING`, `ORPHANED`, `TEMPORARY`, `INVALID_PATH`, `SYMLINK_OR_ESCAPE`, and `UNREADABLE`, with active-file awareness and zero disk/DB mutation.

### Gate 3 — Storage Hardening, Rollback Logging & Recoverable Deletion
- [`backend/app/services/storage_service.py`](../backend/app/services/storage_service.py):
  - Added thread-safe in-flight tracking (`track_active_storage_file`, `get_active_storage_files`).
  - Hardened `delete_stored_file()` with symlink, directory, dotfile (`.quarantine`), `.tmp`, and path-traversal guards.
  - Added `move_to_quarantine()`, collision-safe `restore_from_quarantine()`, and `purge_quarantined_file()`.
- [`backend/app/services/document_service.py`](../backend/app/services/document_service.py):
  - Wrapped `ingest_and_process_from_path()` and `ingest_and_process_document()` in `track_active_storage_file()`.
  - Updated `_extract_and_persist()` rollback to inspect `(deleted, err)` from `delete_stored_file()`, log failures, and persist `StorageCleanupAuditRecord(action="UPLOAD_ROLLBACK", status="FAILED")` without masking the primary exception.
  - Updated `delete_document()` to stage the PDF into `quarantine_dir` before `db.commit()`, restore it if `db.commit()` fails (recording a `DELETE_ROLLBACK_RESTORE` failure audit if restore fails), and purge the staged file after `db.commit()` succeeds.
- [`backend/app/api/routes/documents.py`](../backend/app/api/routes/documents.py):
  - Passed `quarantine_dir=settings.resolved_quarantine_dir` to `delete_document()`.

### Gate 4 — Persistent Audit/Quarantine Schema, Lifecycle Service & Admin API
- [`backend/app/models/storage_audit.py`](../backend/app/models/storage_audit.py):
  - `StorageCleanupAuditRecord` (`storage_cleanup_audits`)
  - `StorageQuarantineItemRecord` (`storage_quarantine_items`)
- [`backend/alembic/versions/0006_phase_g_storage_audit.py`](../backend/alembic/versions/0006_phase_g_storage_audit.py):
  - Alembic migration `0005_phase_f_authentication_rbac -> 0006_phase_g_storage_audit` creating both tables and indexes; registered in [`backend/app/core/database.py`](../backend/app/core/database.py), [`backend/alembic/env.py`](../backend/alembic/env.py), and [`backend/app/core/migrations.py`](../backend/app/core/migrations.py).
- [`backend/app/services/storage_lifecycle_service.py`](../backend/app/services/storage_lifecycle_service.py) & [`backend/app/schemas/storage.py`](../backend/app/schemas/storage.py):
  - `get_storage_health()`, `get_storage_audit_response()`, `dry_run_orphan_cleanup()`, `execute_orphan_cleanup()` (requires `STORAGE_CLEANUP_ENABLED=true` and `confirm=true`, enforces grace period, active-file locks, and DB revalidation), `list_quarantine_items()`, `restore_quarantined_item()` (collision-safe), and `purge_expired_quarantine_items()` (retention-enforced).
- [`backend/app/api/routes/admin_storage.py`](../backend/app/api/routes/admin_storage.py) registered in [`backend/app/main.py`](../backend/app/main.py):
  - `GET /api/v1/admin/storage/health`
  - `GET /api/v1/admin/storage/audit`
  - `POST /api/v1/admin/storage/cleanup/dry-run`
  - `POST /api/v1/admin/storage/cleanup/execute`
  - `GET /api/v1/admin/storage/quarantine`
  - `POST /api/v1/admin/storage/quarantine/{item_id}/restore`
  - `POST /api/v1/admin/storage/quarantine/purge`
  - All endpoints require `ADMIN` role (`401` unauthenticated, `403` `ENGINEER`/`REVIEWER`).

---

## 3. Verification Summary (Gate 5)

| Test Suite | Scope | Result |
|---|---|---|
| `tests/test_storage_integrity.py` | Read-only scanner classifications, empty/missing dirs | 2 passed |
| `tests/test_storage_cleanup.py` | Directory/protected-name guards, failure injection (DB commit failure, restore failure, staging failure, upload rollback failure), active-file lock | 6 passed |
| `tests/test_storage_lifecycle.py` | Dry-run, policy confirmation guards, grace period, quarantine, collision-safe restore, retention purge | 1 passed |
| `tests/test_storage_authorization.py` | `401`/`403`/`200`/`400` RBAC & end-to-end admin storage API flow | 1 passed |
| `tests/test_phase_g_migrations.py` | Fresh `0006` upgrade, `compare_metadata == []`, Phase F -> G record preservation | 2 passed |
| **Full Backend Suite** | `.\.venv\Scripts\python.exe -m pytest -v -rs` | **115 passed, 2 skipped, 0 failed** |
