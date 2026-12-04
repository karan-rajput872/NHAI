# Phase G — Storage Lifecycle Architecture & Risk Audit (`Gate 1`)

## 1. Current Storage Directories & Configuration
Defined in `backend/app/core/config.py`:
- **Managed Storage Root:** `upload_storage_dir = "data/uploads"` (resolved relative to `BACKEND_ROOT` via `Settings.resolved_upload_dir`).
- **Temporary Upload Directory:** `temp_upload_dir = ".tmp_uploads"` (resolved relative to `BACKEND_ROOT` via `Settings.resolved_temp_dir`).
- **Upload Size Limit:** `max_upload_size_mb = 25` (`26,214,400` bytes).
- **Missing Lifecycle Controls:** No quarantine directory, no orphan grace period, no quarantine retention policy, and no cleanup enable/audit settings exist.

## 2. Internal File Naming & Database References
- **Permanent Stored Files:** `{document_id}.pdf` (`storage_service.generate_storage_filename(document_id)`).
- **Database Reference:** `DocumentRecord.storage_filename` (`String(255)`, unique, non-nullable) in `documents` (`backend/app/models/document.py`). Ownership & grouping are tracked via `DocumentRecord.project_id` and `DocumentRecord.owner_user_id` (`ON DELETE SET NULL`).
- **Temporary Files:**
  - Streaming upload stage: `dpr_upload_<random>.tmp` in `temp_upload_dir`.
  - Atomic store stage: `dpr_store_<random>.tmp` in `upload_storage_dir`.

## 3. Current Upload & Temporary-File Lifecycle
1. `POST /api/v1/documents` (`backend/app/api/routes/documents.py`) authenticates the user (`require_engineer_or_admin`) and authorizes `project_id` if provided.
2. `stream_upload_to_temp_file()` (`backend/app/document_processing/pdf_processor.py`) streams 64 KB chunks into `temp_upload_dir/dpr_upload_*.tmp`, enforcing the 25 MB limit and `%PDF-` magic-byte header.
3. `ingest_and_process_from_path()` (`backend/app/services/document_service.py`) validates PDF readability (`_validate_pdf_file_structure`), then calls `save_upload_from_path()` (`backend/app/services/storage_service.py`), which copies to `upload_storage_dir/dpr_store_*.tmp` and atomically renames via `os.replace()` to `upload_storage_dir/{document_id}.pdf`.
4. `_extract_and_persist()` runs text/layout/table extraction and commits `DocumentRecord`, `DocumentPageRecord`, and `DocumentTableRecord` to the DB.
5. `documents.py` `finally:` calls `safe_unlink(temp_path)` and closes `UploadFile`.

## 4. Current Deletion & Project Interaction Behavior
- **Document Deletion (`document_service.delete_document`):**
  1. Calls `delete_stored_file(storage_dir, doc.storage_filename)` (`os.unlink`) **before** `db.delete(doc); db.commit()`.
  2. Commits DB cascade deletion (`pages`, `tables`, `entities`, `validation_results`, `review_observations`, `observation_evidences`).
- **Project Deletion (`project_service.delete_project`):**
  - Unassigns `documents.project_id = NULL` and `validation_results.project_id = NULL` (`ON DELETE SET NULL`), preserving all `DocumentRecord` rows and their physical PDFs.
- **Authorization Boundaries:**
  - Phase F enforces `ADMIN`, `ENGINEER` (owner), and `REVIEWER` (explicit `ProjectMembershipRecord`) access; unassigned legacy documents (`owner_user_id IS NULL`) remain `ADMIN`-only.

## 5. Existing Gaps & Data-Loss Risks
1. **Irreversible File Loss on DB Commit Failure During `delete_document` (HIGH RISK):** Because `delete_stored_file()` permanently unlinks the PDF *before* `db.commit()`, a DB commit failure permanently destroys the physical file while leaving the DB record intact.
2. **Swallowed Cleanup Errors on Upload Rollback:** On failure in `_extract_and_persist()`, `delete_stored_file()` is called without checking its `(deleted, error)` return tuple, silently leaving orphaned `{document_id}.pdf` files on Windows file-lock or I/O errors.
3. **No Storage Inventory / Integrity Auditing:** No mechanism detects orphaned files, missing referenced files, abandoned `.tmp` files, unexpected directories, or symlink/path escapes.
4. **No Safe Orphan Cleanup or Quarantine:** No dry-run mode, grace period (`STORAGE_ORPHAN_GRACE_PERIOD_HOURS`), quarantine/restore workflow, or cleanup audit trail exists.
5. **Directory Edge Case in `delete_stored_file`:** `delete_stored_file()` does not explicitly guard against `target_path.is_dir()` before `os.unlink()`.

## 6. Proposed Phase G Lifecycle Architecture
1. **Configuration (`app/core/config.py`, `.env.example`):**
   - Add `storage_quarantine_dir` (default `"data/quarantine"`), `storage_orphan_grace_period_hours` (default `72`), `storage_quarantine_retention_days` (default `30`), `storage_cleanup_enabled` (default `False`), and `storage_max_audit_items` (default `500`).
2. **Read-Only Integrity Scanner (`app/services/storage_integrity_service.py` — Gate 2):**
   - Compares `DocumentRecord` rows with files in `resolved_upload_dir` and `resolved_temp_dir`.
   - Classifies: `healthy`, `missing_files`, `orphaned_files`, `abandoned_temp_files`, `invalid_paths` (traversal, symlink escape, directory instead of file, invalid filename), and `unreadable_files`, returning sanitized summaries (no raw host paths exposed to non-admins).
3. **Safe Upload, Quarantine & Deletion Coordination (Gate 3):**
   - **Upload:** Log/surface any rollback `delete_stored_file` failure explicitly so reconciliation can track it.
   - **Document Deletion:** Stage the physical PDF into `quarantine_dir` (`os.replace` / copy+unlink) *before* `db.commit()`. If `db.commit()` fails, **restore** the file from quarantine back to `upload_storage_dir`; once `db.commit()` succeeds, unlink the staged file (or retain in quarantine if policy requires).
   - **Orphan Cleanup:** Dry-run by default; `execute` requires explicit confirmation + `storage_cleanup_enabled=True`, revalidates DB absence + regular file + containment + `mtime` older than `grace_period_hours`, moves eligible orphans to `quarantine_dir` with JSON metadata sidecar, supports `restore`, and purges quarantine items only after `quarantine_retention_days`.
4. **Persistent Audit Trail & Migration `0006_phase_g_storage_audit` (Gate 4):**
   - Add `storage_cleanup_audits` table via additive Alembic migration `0006` (revising `0005_phase_f_authentication_rbac`) to record `operation_id`, `actor_user_id`, `action`, `candidate_filename`, `file_size_bytes`, `original_mtime`, `status`, `detail`, and `created_at`.
5. **ADMIN-Only Storage API (`app/api/routes/admin_storage.py`):**
   - `GET /api/v1/admin/storage/audit`
   - `POST /api/v1/admin/storage/cleanup/dry-run`
   - `POST /api/v1/admin/storage/cleanup/execute`
   - `GET /api/v1/admin/storage/quarantine`
   - `POST /api/v1/admin/storage/quarantine/{item_id}/restore`
   - `DELETE /api/v1/admin/storage/quarantine/{item_id}` (retention-checked purge)
   All protected by `require_admin`.
