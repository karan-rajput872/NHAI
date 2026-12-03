# Milestone 1: P0 Backend Hardening Report

**Project:** DPR Intelligence — NHAI Innovation Hackathon 8.0  
**Date:** 2026-12-03  
**Decision:** **P0 HARDENING ACCEPTED**

---

## 1. Previous Defect
1. **Unbounded RAM upload (`P0-1`):** `upload_document` and `process_document` called `await file.read()`, buffering the entire uploaded PDF into memory before checking `max_upload_size_bytes`.
2. **Event-loop blocking (`P0-2`):** Both `async def` upload routes ran synchronous PyMuPDF and `pdfplumber` parsing directly on the FastAPI event loop.
3. **Strict MIME matching (`P0-3`):** `validate_upload_metadata` compared `content_type.lower()` directly against `ALLOWED_CONTENT_TYPES`, rejecting valid parameterized headers such as `application/pdf; charset=utf-8`.
4. **CWD-dependent `.env` loading (`P0-4`):** `Settings.model_config` used `env_file=".env"`, which only loaded `backend/.env` when started from `backend/` and lacked `gt=0` validation on `max_upload_size_mb`.

## 2. Root Cause
- Stage 1/2 routes read `UploadFile` in a single `await file.read()` call and invoked synchronous extraction helpers inline.
- `validate_upload_metadata` did not strip `;` MIME parameters.
- `Settings` used a relative `env_file` path instead of `BACKEND_ROOT / ".env"`.

## 3. Files Changed
- [config.py](file:///c:/Users/KIIT/OneDrive/Documents/DPR-Intelligence/backend/app/core/config.py) — Anchored `ENV_FILE_PATH = BACKEND_ROOT / ".env"` and added `Field(default=25, gt=0)` on `max_upload_size_mb`.
- [pdf_processor.py](file:///c:/Users/KIIT/OneDrive/Documents/DPR-Intelligence/backend/app/document_processing/pdf_processor.py) — Added `normalize_content_type`, `validate_filename_and_mime`, `stream_upload_to_temp_file` (64 KB chunked streaming with early size/magic-byte checks), `extract_pdf_text_from_path`, and `safe_unlink` (Windows file-lock retry).
- [storage_service.py](file:///c:/Users/KIIT/OneDrive/Documents/DPR-Intelligence/backend/app/services/storage_service.py) — Added `save_upload_from_path` for atomic chunked copy from validated temp file to private UUID storage.
- [document_service.py](file:///c:/Users/KIIT/OneDrive/Documents/DPR-Intelligence/backend/app/services/document_service.py) — Added `ingest_and_process_from_path` sharing `_extract_and_persist` and `_validate_pdf_file_structure` with `ingest_and_process_document`.
- [documents.py](file:///c:/Users/KIIT/OneDrive/Documents/DPR-Intelligence/backend/app/api/routes/documents.py) — Updated `upload_document` and `process_document` to stream in bounded chunks and offload synchronous PDF/table/DB persistence to `starlette.concurrency.run_in_threadpool`, with `safe_unlink` cleanup in `finally`.
- [test_p0_hardening.py](file:///c:/Users/KIIT/OneDrive/Documents/DPR-Intelligence/backend/tests/test_p0_hardening.py) — Added P0 regression tests for upload validation, MIME normalization, encrypted PDFs, temp cleanup, threadpool offloading, and config `.env` stability.

## 4. Implementation Details
- **Bounded Streaming (`stream_upload_to_temp_file`):** Validates filename, `.pdf` extension, and normalized MIME type before reading any bytes; streams `UploadFile` in 64 KB chunks to a private temp file; checks `%PDF-` magic header on the initial 64-byte sample and aborts immediately with `FileTooLargeError` (`413`) if `total_bytes > max_size_bytes`.
- **Threadpool Offloading (`run_in_threadpool`):** `upload_document` offloads `ingest_and_process_from_path`, and `process_document` offloads `extract_pdf_text_from_path`.
- **MIME Normalization (`normalize_content_type`):** Splits on `;`, strips whitespace, lowercases, and validates against `{"application/pdf", "application/x-pdf", "application/octet-stream"}`.

## 5. Security Considerations
- No full-file second RAM buffer is created during upload.
- UUID-based internal filenames (`<uuid>.pdf`), `resolve_safe_storage_path` traversal guards, and overwrite refusal are preserved.
- Pre-storage PDF structure validation (`_validate_pdf_file_structure`) uses `mmap.mmap` + `gc.collect()` when validating a streamed temp file so corrupted or encrypted PDFs never enter `backend/data/uploads/`, never leave partial database records, and never leak Windows file handles.
- `safe_unlink` retries briefly after `gc.collect()` on Windows `PermissionError` so failed uploads do not leave orphaned files in `.tmp_uploads/`.

## 6. Tests Added
In [test_p0_hardening.py](file:///c:/Users/KIIT/OneDrive/Documents/DPR-Intelligence/backend/tests/test_p0_hardening.py):
1. `test_p0_upload_validation_mime_encrypted_and_cleanup` (valid PDF + `charset=utf-8` on `/documents` and `/process`, invalid MIME, invalid `.txt` extension, invalid signature, corrupted PDF, encrypted PDF, empty PDF, oversized PDF, clean `.tmp_uploads/`, no partial DB records).
2. `test_p0_threadpool_offloading_used_for_pdf_routes` (verifies `run_in_threadpool` is called for both `ingest_and_process_from_path` and `extract_pdf_text_from_path`).
3. `test_p0_config_env_file_stability_and_env_precedence` (verifies `ENV_FILE_PATH == BACKEND_ROOT / ".env"`, loading from custom CWD, and explicit OS env var precedence).

## 7. Original Test Results vs. New Test Results
- **Before Milestone 1:** `16 passed, 0 failed, 2 warnings`.
- **After Milestone 1 (`.\.venv\Scripts\python.exe -m pytest -v`):** **`19 passed, 0 failed, 0 skipped, 2 warnings in 8.85s`** (16 original/Stage 2 tests + 3 new P0 tests).

## 8. Remaining Warnings
1. `FutureWarning` from untouched `backend/tests/test_api.py` importing `fitz` (application code in `app/` uses `import pymupdf`).
2. `StarletteDeprecationWarning` regarding `httpx` with `starlette.testclient`.

## 9. API Compatibility Results
- All 10 existing `/api/v1` route operations (`health`, `documents` CRUD/list/status/pages/tables, and `documents/process`) preserve their exact URL paths, HTTP status codes, and Pydantic response schemas. No frontend changes were required.

## 10. Remaining Limitations
- Live standalone Uvicorn/browser E2E testing was not re-run in this Milestone 1 task (verified via FastAPI `TestClient` and repo-root Python import check).
- Stage 3+ modules (`extraction`, `validation`, `evidence`, `reports`) and OCR execution remain out of scope for Milestone 1.

## 11. Exact Verification Commands (PowerShell)

```powershell
# From repository root (C:\Users\KIIT\OneDrive\Documents\DPR-Intelligence)
backend\.venv\Scripts\python.exe -c "import sys; sys.path.insert(0, 'backend'); from app.main import app; from app.core.config import get_settings; print('IMPORT_OK:', app.title, get_settings().max_upload_size_mb)"

# From backend directory
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```
