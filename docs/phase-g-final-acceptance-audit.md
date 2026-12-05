# Phase G — Final Independent Acceptance Audit

**Project:** DPR Intelligence — NHAI Innovation Hackathon 8.0  
**Scope:** Storage Lifecycle Management, Integrity Auditing, Quarantine & Recovery (Gates 1–6)  
**Audit Mode:** Read-only, source-level verification  
**Final Verdict:** **ACCEPTED WITH DOCUMENTED LIMITATIONS**

---

## 1. Executive Summary & Verdict

Phase G is **ACCEPTED WITH DOCUMENTED LIMITATIONS**.

The implementation delivers a cohesive, non-destructive-by-default storage lifecycle architecture: read-only DB-to-disk integrity auditing, quarantine-staged document deletion with DB-failure restoration, upload-rollback failure auditing, grace-period-gated orphan quarantine, collision-safe restoration, retention-enforced purge, persistent audit/quarantine tables (`0006_phase_g_storage_audit`), and `ADMIN`-only `/api/v1/admin/storage/*` endpoints. All **115** SQLite-backed backend tests (including **12** Phase G tests) pass with **0** failures.

Acceptance is qualified by documented architectural limitations (single-process in-memory active-file lock, crash window between `move_to_quarantine()` and `db.commit()` without a pre-operation WAL/journal row, and absence of a dedicated failure-injection test for `purge_quarantined_file()` failure) as well as unexecuted external prerequisites (**PostgreSQL** and **Tesseract**).

---

## 2. Detailed Audit Findings by Area

### 2.1 Crash Recovery (`delete_document()`)
- **Inspected:** `delete_document()` in `backend/app/services/document_service.py` (lines 676–746), `move_to_quarantine()` / `restore_from_quarantine()` / `purge_quarantined_file()` in `backend/app/services/storage_service.py` (lines 177–249).
- **Observed sequence:**
  1. `move_to_quarantine()` moves the PDF from `storage_dir` to `quarantine_dir/<uuid>_<storage_filename>` before any DB mutation.
  2. `db.delete(doc)` and `db.commit()` remove the `DocumentRecord` and cascading children.
  3. `purge_quarantined_file()` unlinks the staged file from `quarantine_dir`.
- **Findings:**
  - **Unrecoverable/Manual Crash Window A (between step 1 and step 2):** No pre-operation journal or `StorageQuarantineItemRecord` is written prior to `move_to_quarantine()`. If the process terminates abnormally after `move_to_quarantine()` succeeds and before `db.commit()` completes, the `DocumentRecord` remains in the database while its PDF resides in `quarantine_dir` without a `storage_quarantine_items` row. On restart, `audit_storage_integrity()` will report the document as `MISSING`, requiring manual operator inspection of `quarantine_dir` to recover the staged file.
  - **Crash Window B (between step 2 and step 3):** If the process crashes after `db.commit()` and before `purge_quarantined_file()`, the DB record is already deleted and an untracked file remains in `quarantine_dir` (disk-space leak only, no data-integrity loss).
  - Similarly, in `execute_orphan_cleanup()` (`backend/app/services/storage_lifecycle_service.py`, lines 421–517), `StorageQuarantineItemRecord` is committed *after* `move_to_quarantine()`, leaving an untracked file in `quarantine_dir` if a hard process crash occurs between the move and `db.commit()`.

### 2.2 Concurrency
- **Inspected:** `track_active_storage_file()`, `get_active_storage_files()`, and `restore_from_quarantine()` in `backend/app/services/storage_service.py`; callers `ingest_and_process_from_path()` and `ingest_and_process_document()` in `backend/app/services/document_service.py`; `execute_orphan_cleanup()` and `restore_quarantined_item()` in `backend/app/services/storage_lifecycle_service.py`.
- **Findings:**
  - **Process-local lock:** `_ACTIVE_STORAGE_LOCK` (`threading.Lock`) and `_ACTIVE_STORAGE_FILES` (`dict[str, int]`) protect against concurrent threads within a single Python worker process only. Multi-worker deployments (`uvicorn --workers > 1` or Gunicorn) do not share this state across processes; the 72-hour default grace period (`storage_orphan_grace_period_hours=72`) mitigates immediate races on newly created files.
  - **Dry-run vs. execute race:** `execute_orphan_cleanup()` does not blindly replay a dry-run snapshot; it re-runs `_evaluate_orphan_candidates()` and re-checks `get_active_storage_files()` and `DocumentRecord.storage_filename` immediately before `move_to_quarantine()`.
  - **TOCTOU window on restore:** `restore_from_quarantine()` checks `if dst_path.exists(): raise StorageError(...)` before calling `os.replace(src_path, dst_path)`. Because `os.replace` overwrites an existing target if one is created concurrently between the `exists()` check and `os.replace()`, a race with a concurrent writer creating the same filename is theoretically possible (mitigated by UUID-based filenames).

### 2.3 Deletion and Rollback
- **Inspected:** `_record_storage_failure_audit()`, `_extract_and_persist()`, and `delete_document()` in `backend/app/services/document_service.py`.
- **Findings:**
  - On `SQLAlchemyError` during `delete_document()` commit, `db.rollback()` runs and `restore_from_quarantine()` restores the staged PDF to `storage_dir`, then `DatabaseOperationError` is raised.
  - If `restore_from_quarantine()` raises `StorageError`, `_record_storage_failure_audit()` logs the error and best-effort persists `StorageCleanupAuditRecord(action="DELETE_ROLLBACK_RESTORE", status="FAILED", error_code="RESTORE_AFTER_DB_FAILURE_FAILED", quarantine_filename=staged_q_name)` without masking `DatabaseOperationError`; the staged file remains preserved in `quarantine_dir`.
  - If post-commit `purge_quarantined_file()` returns `(False, purge_err)`, `_record_storage_failure_audit()` persists `StorageCleanupAuditRecord(action="DOCUMENT_DELETE_PURGE", status="FAILED", error_code="QUARANTINE_PURGE_FAILED", quarantine_filename=staged_q_name)` so the quarantined file is not silently lost.
  - In `_extract_and_persist()`, rollback checks `(deleted, rollback_err) = delete_stored_file(...)` and records `UPLOAD_ROLLBACK` (`FAILED`) on failure without masking the original `DatabaseOperationError` or extraction exception.

### 2.4 Integrity Scanner & Orphan Cleanup
- **Inspected:** `audit_storage_integrity()` in `backend/app/services/storage_integrity_service.py`; `dry_run_orphan_cleanup()` and `execute_orphan_cleanup()` in `backend/app/services/storage_lifecycle_service.py`; `Settings` in `backend/app/core/config.py`.
- **Findings:**
  - All 7 classifications (`HEALTHY`, `MISSING`, `ORPHANED`, `TEMPORARY`, `INVALID_PATH`, `SYMLINK_OR_ESCAPE`, `UNREADABLE`) are implemented and verified.
  - Containment checks (`is_valid_storage_filename()`, `_check_entry_containment()`, `entry.is_symlink()`, `entry.is_dir(follow_symlinks=False)`) reject symlinks, directories, and path escapes. `.quarantine` is skipped during upload scanning; `.tmp` files (`dpr_upload_*`, `dpr_store_*`) are classified `TEMPORARY` with `eligible_for_quarantine=False`.
  - Defaults confirmed in `Settings`: `storage_orphan_grace_period_hours=72`, `storage_quarantine_retention_days=30`, `storage_cleanup_enabled=False`, `storage_max_audit_items=500`.
  - `dry_run_orphan_cleanup()` performs zero filesystem mutations and records a `CLEANUP_DRY_RUN` audit row.

### 2.5 Admin API & Authorization
- **Inspected:** `backend/app/api/routes/admin_storage.py`, `backend/app/schemas/storage.py`, `backend/app/main.py`.
- **Findings:**
  - All 7 endpoints under `/api/v1/admin/storage` (`GET /health`, `GET /audit`, `POST /cleanup/dry-run`, `POST /cleanup/execute`, `GET /quarantine`, `POST /quarantine/{item_id}/restore`, `POST /quarantine/purge`) depend on `require_admin` (`ADMIN` role only).
  - `execute` and `purge` enforce both `storage_cleanup_enabled=True` and `confirm=True`, returning `400 Bad Request` otherwise.
  - `restore_quarantined_item()` refuses to overwrite existing files (`409 Conflict`).
  - API responses expose only flat storage filenames/identifiers and operational counts, omitting raw host directory paths.

### 2.6 Migration & Persistence
- **Inspected:** `backend/alembic/versions/0006_phase_g_storage_audit.py`, `backend/app/models/storage_audit.py`, `backend/app/core/migrations.py`, `git status --short backend/alembic/versions`.
- **Findings:**
  - `0006_phase_g_storage_audit` chains cleanly from `0005_phase_f_authentication_rbac`; historical migrations `0001`–`0005` are untouched.
  - Both `storage_cleanup_audits` and `storage_quarantine_items` use portable SQLAlchemy types (`String`, `Integer`, `Text`, `DateTime(timezone=True)`, `JSON`), `ondelete="SET NULL"` FK to `users.id`, and appropriate indexes (`ix_quarantine_state_quarantined_at`, etc.).
  - `test_phase_g_migrations.py` verifies `compare_metadata(mc, Base.metadata) == []` and Phase F (`0005`) -> Phase G (`0006`) record preservation.

### 2.7 Tests & Baseline Reconciliation
- **Inspected:** `tests/test_storage_integrity.py` (2), `tests/test_storage_cleanup.py` (6), `tests/test_storage_lifecycle.py` (1), `tests/test_storage_authorization.py` (1), `tests/test_phase_g_migrations.py` (2).
- **Findings:**
  - All 12 Phase G tests use `tmp_path` for isolated SQLite databases and temporary storage directories; real `data/uploads` and production DBs are untouched.
  - **Coverage gap:** `purge_quarantined_file()` failure handling in `delete_document()` and `purge_expired_quarantine_items()` has no dedicated failure-injection test.
  - **Reconciliation:** Phase F baseline (`103 passed, 2 skipped, 1 warning`) + `12` new Phase G tests = **`115 passed, 2 skipped, 0 failed, 1 warning`**.

---

## 3. Acceptance Matrix (G-01 through G-22)

| ID | Criterion | Status | Evidence / Notes |
|---|---|---|---|
| G-01 | Phase G storage architecture audit documented | **PASS** | `docs/phase-g-storage-audit.md` |
| G-02 | Configurable quarantine, grace period (72h), retention (30d), cleanup opt-in (false) | **PASS** | `app/core/config.py:84-88`, `.env.example` |
| G-03 | Read-only integrity scanner with DB-to-disk reconciliation | **PASS** | `storage_integrity_service.py:audit_storage_integrity` |
| G-04 | Integrity classifications (healthy, missing, orphaned, temp, invalid, symlink, unreadable) | **PASS** | `storage_integrity_service.py:135-370` |
| G-05 | Symlink, directory, dotfile, `.tmp`, and traversal guards in `delete_stored_file()` | **PASS** | `storage_service.py:136-175`, `test_storage_cleanup.py` |
| G-06 | In-flight upload/processing tracking (`track_active_storage_file`) | **PASS (Limited)** | `storage_service.py:17-38`; process-local only |
| G-07 | Upload rollback failure logged/audited without masking original exception | **PASS** | `document_service.py:131-175`, `test_storage_cleanup.py` |
| G-08 | Recoverable `delete_document()` stages to quarantine before DB commit | **PASS** | `document_service.py:676-700` |
| G-09 | `delete_document()` restores staged file on DB commit failure | **PASS** | `document_service.py:703-725`, `test_storage_cleanup.py` |
| G-10 | `delete_document()` records failure audit if restore or post-commit purge fails | **PASS (Partial test)** | `document_service.py:713-739`; restore failure tested, purge failure not directly injected |
| G-11 | Crash recovery across process crash between disk move and DB commit | **PARTIAL** | No pre-operation journal row before `move_to_quarantine()` |
| G-12 | Dry-run cleanup performs zero disk mutations and logs audit | **PASS** | `storage_lifecycle_service.py:dry_run_orphan_cleanup` |
| G-13 | Cleanup execution requires `STORAGE_CLEANUP_ENABLED=true` and `confirm=true` | **PASS** | `storage_lifecycle_service.py:353-360` |
| G-14 | Cleanup revalidates active-file locks and DB references before quarantine move | **PASS** | `storage_lifecycle_service.py:391-420` |
| G-15 | 72-hour default orphan grace period enforced | **PASS** | `storage_lifecycle_service.py:266-269`, `test_storage_lifecycle.py` |
| G-16 | Collision-safe quarantine restoration (no overwrite) | **PASS** | `storage_service.py:218-221`, `storage_lifecycle_service.py:595-598` |
| G-17 | Retention-enforced permanent quarantine purge (30d default, `confirm=true`) | **PASS** | `storage_lifecycle_service.py:purge_expired_quarantine_items` |
| G-18 | `ADMIN`-only `/api/v1/admin/storage/*` endpoints (`401`/`403` enforced) | **PASS** | `admin_storage.py`, `test_storage_authorization.py` |
| G-19 | Sanitized API responses (no raw host paths) | **PASS** | `schemas/storage.py`, `storage_integrity_service.py` |
| G-20 | Alembic migration `0006` chains from `0005` with metadata parity & preserved records | **PASS** | `0006_phase_g_storage_audit.py`, `test_phase_g_migrations.py` |
| G-21 | Isolated `tmp_path` test suite passes without touching real storage | **PASS** | `115 passed, 2 skipped, 0 failed` |
| G-22 | Live PostgreSQL & Tesseract verification | **PENDING** | External prerequisites unavailable in environment |

---

## 4. Confirmed Defects vs. Unverified Risks

### Confirmed Minor Gaps / Limitations
1. **No pre-operation journal row before `move_to_quarantine()` in `delete_document()` / `execute_orphan_cleanup()` (Medium):** A hard process crash between `move_to_quarantine()` and `db.commit()` leaves an untracked file in `quarantine_dir` without a `storage_quarantine_items` record.
2. **Process-local active-file lock (Low–Medium):** `track_active_storage_file()` uses an in-memory `threading.Lock` rather than a cross-process/DB lock; mitigated by the 72-hour grace period.
3. **Missing failure-injection test for `purge_quarantined_file()` failure (Low):** `DOCUMENT_DELETE_PURGE` and `QUARANTINE_PURGE` failure audit branches are implemented but not directly exercised by a unit test.

### Unverified Risks (External Prerequisites)
1. **PostgreSQL live execution:** `0006_phase_g_storage_audit` and `storage_cleanup_audits` / `storage_quarantine_items` queries have not been executed against a live PostgreSQL server (`TEST_POSTGRES_URL` unavailable).
2. **Real Tesseract OCR:** Inherited OCR binary test remains skipped (`tesseract.exe` unavailable).

---

## 5. Prioritized Remediation (If Hardening Further)

1. **[Medium]** Insert a `PENDING` `StorageQuarantineItemRecord` (or `StorageCleanupAuditRecord`) before `move_to_quarantine()` in `delete_document()` and `execute_orphan_cleanup()`, then update it to `PURGED` / `QUARANTINED` on completion so crash recovery can reconcile `quarantine_dir` automatically.
2. **[Low]** Add unit tests monkeypatching `purge_quarantined_file` to return `(False, "simulated purge error")` in `tests/test_storage_cleanup.py` and `tests/test_storage_lifecycle.py`.
3. **[Low]** When deploying with multiple API worker processes, ensure orphan cleanup runs only on a single designated worker or back active-file tracking with a DB/Redis lease.

---

## 6. Verified Test Commands & Results

- `git status --short backend/alembic/versions` -> Only `backend/alembic/versions/0006_phase_g_storage_audit.py` is new; `0001`–`0005` are unmodified.
- `cd backend; .\.venv\Scripts\python.exe -m pytest -v -rs` -> **`115 passed, 2 skipped, 0 failed, 1 warning in 56.79s`**
  - Skipped:
    1. `tests/test_ocr.py::test_real_tesseract_ocr_scanned_rotated_table_and_stage3` (`tesseract.exe` not found)
    2. `tests/test_phase_e_postgres_integration.py::test_postgresql_migrations_crud_integrity_transactions_and_phase_a_d` (`TEST_POSTGRES_URL` not configured)
