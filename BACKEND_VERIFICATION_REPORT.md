# Backend Verification Report — DPR Intelligence (NHAI Innovation Hackathon 8.0)

**Target:** `NHAI/backend` (`commit 777edc3`)  
**Verification Date:** 2026-12-03  
**Environment Limitations:** No `.venv` exists in `backend/` and no `.env` file exists (only [.env.example](backend/.env.example)); no sample DPR PDFs exist in the repository (`docs/` and `sample_outputs/` are absent), so PDF tests used synthetically generated multi-page, image-only, encrypted, and malformed PDFs via PyMuPDF.

---

## 1. Dependency & Environment Verification

| Check / Package | Expected ([requirements.txt](backend/requirements.txt)) | Actual Installed (`Python 3.12.10`) | Status | Source |
| :--- | :--- | :--- | :--- | :--- |
| `fastapi` | `>=0.115.0` | `0.104.1` (`starlette 0.27.0`) | **FAIL** (incompatible) | [requirements.txt](backend/requirements.txt#L1) |
| `uvicorn` | `>=0.32.0` | `0.24.0` | **FAIL** (below minimum) | [requirements.txt](backend/requirements.txt#L2) |
| `python-multipart` | `>=0.0.12` | `0.0.6` | **FAIL** (below minimum) | [requirements.txt](backend/requirements.txt#L3) |
| `pymupdf` | `>=1.24.0` | `1.27.2.3` | **PASS** | [requirements.txt](backend/requirements.txt#L4) |
| `pdfplumber` | `>=0.11.0` | `0.11.9` (unused in code) | **PASS** | [requirements.txt](backend/requirements.txt#L5) |
| `pydantic` | `>=2.9.0` | `2.13.4` | **PASS** | [requirements.txt](backend/requirements.txt#L6) |
| `pydantic-settings` | `>=2.6.0` | `2.1.0` | **FAIL** (below minimum) | [requirements.txt](backend/requirements.txt#L7) |
| `pytest` | `>=8.3.0` | `9.1.1` | **PASS** | [requirements.txt](backend/requirements.txt#L8) |
| `httpx` | `>=0.27.0` | `0.25.2` | **FAIL** (below minimum) | [requirements.txt](backend/requirements.txt#L9) |
| `.env` presence | Optional `.env` override | `.env exists: False` (uses defaults) | **PASS** (fallback defaults active) | [config.py](backend/app/core/config.py#L8-L23) |

---

## 2. Live Server, Route Registration & Functional Verification

All live tests below were executed against `uvicorn app.main:app --host 127.0.0.1 --port 8019` (and `TestClient` where noted).

| Test Name | Expected Result | Actual Result | Status | Error Details | Relevant Source File |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `live_server_startup` | Uvicorn starts and serves `/api/v1/health` with HTTP 200 | Started and responded `200` on `127.0.0.1:8019` | **PASS** | — | [main.py](backend/app/main.py#L11-L35) |
| `openapi_route_registration` | All API routes registered in `/openapi.json` | Registered: `GET /api/v1/health`, `POST /api/v1/documents/process` | **PASS** (no extraction/validation/report routes exist) | — | [main.py](backend/app/main.py#L29-L30) |
| `health_check_live` | HTTP 200 with `{status:"ok", service, version, environment, timestamp}` | HTTP 200: `{"status": "ok", "service": "DPR Intelligence API", "version": "0.1.0", "environment": "development", "timestamp": "..."}` | **PASS** | — | [health.py](backend/app/api/routes/health.py#L12-L21) |
| `cors_preflight_allowed_origin` | HTTP 200 with `Access-Control-Allow-Origin: http://localhost:5173` | HTTP 200, `acao=http://localhost:5173` | **PASS** | — | [main.py](backend/app/main.py#L21-L27) |
| `cors_preflight_disallowed_origin` | Rejected preflight without `ACAO` header | HTTP 400, `acao=None` | **PASS** | — | [main.py](backend/app/main.py#L21-L27) |
| `valid_multipage_pdf_extraction` | HTTP 200 matching `DocumentProcessResponse` with accurate `page_number`, `text`, `char_count`, `total_characters` | HTTP 200: `page_count=2`, `total_characters=168`, `pages[0].char_count=66`, `pages[1].char_count=102`, `file_size_bytes=1370` | **PASS** (table text flattened as plain string) | — | [documents.py](backend/app/api/routes/documents.py#L17-L35), [pdf_processor.py](backend/app/document_processing/pdf_processor.py#L65-L123) |
| `scanned_image_only_pdf` | OCR or scanned-page warning/indicator | HTTP 200 with `total_characters=0`, `pages=[{page_number:1, text:"", char_count:0}]` | **FAIL** (for scanned DPR support) | Silently returns empty text; no OCR or warning | [pdf_processor.py](backend/app/document_processing/pdf_processor.py#L104-L113) |
| `encrypted_pdf_rejection` | HTTP 400 rejecting encrypted PDF | HTTP 400: `{"detail":"Encrypted or password-protected PDFs are not supported."}` | **PASS** | — | [pdf_processor.py](backend/app/document_processing/pdf_processor.py#L96-L99) |
| `non_pdf_extension_rejection` | HTTP 400 | HTTP 400: `{"detail":"Only PDF files (.pdf) are supported."}` | **PASS** | — | [pdf_processor.py](backend/app/document_processing/pdf_processor.py#L42-L43) |
| `fake_magic_bytes_rejection` | HTTP 400 | HTTP 400: `{"detail":"File content is not a valid PDF document."}` | **PASS** | — | [pdf_processor.py](backend/app/document_processing/pdf_processor.py#L59-L60) |
| `corrupted_pdf_rejection` | HTTP 422 | HTTP 422: `{"detail":"Unable to read PDF 'corrupt.pdf'. The file may be corrupted or malformed."}` | **PASS** | — | [pdf_processor.py](backend/app/document_processing/pdf_processor.py#L126-L129) |
| `empty_pdf_rejection` | HTTP 400 | HTTP 400: `{"detail":"Uploaded PDF file is empty."}` | **PASS** | — | [pdf_processor.py](backend/app/document_processing/pdf_processor.py#L50-L51) |
| `unsupported_mime_type` | HTTP 400 (`image/png` with `.pdf`) | HTTP 400: `{"detail":"Unsupported content type 'image/png'. Expected application/pdf."}` | **PASS** | — | [pdf_processor.py](backend/app/document_processing/pdf_processor.py#L45-L48) |
| `parameterized_mime_type` | Accept valid `application/pdf; charset=utf-8` | HTTP 400: `{"detail":"Unsupported content type 'application/pdf; charset=utf-8'. Expected application/pdf."}` | **FAIL** (edge case) | Exact string match rejects valid MIME parameters | [pdf_processor.py](backend/app/document_processing/pdf_processor.py#L45-L48) |
| `octet_stream_mime_type` | Allow or reject `application/octet-stream` per `ALLOWED_CONTENT_TYPES` | HTTP 200, `page_count=2` | **PASS** (matches code policy) | — | [pdf_processor.py](backend/app/document_processing/pdf_processor.py#L12-L16) |
| `path_traversal_filename` | Sanitize `../../etc/evil.pdf` to `evil.pdf` | HTTP 200, `document_name='evil.pdf'` | **PASS** | — | [pdf_processor.py](backend/app/document_processing/pdf_processor.py#L38) |
| `whitespace_only_filename` | HTTP 400 | HTTP 400: `{"detail":"Uploaded file must have a valid filename."}` | **PASS** | — | [pdf_processor.py](backend/app/document_processing/pdf_processor.py#L39-L40) |
| `missing_file_field` | HTTP 422 validation error | HTTP 422: Pydantic `Field required` on `body.file` | **PASS** | — | [documents.py](backend/app/api/routes/documents.py#L23) |
| `oversized_pdf_live (>25 MB)` | HTTP 413 Payload Too Large | Timed out (`httpx.ReadTimeout` after 60s) | **FAIL** | Slow >25 MB upload read/multipart parse + 413 handler crash | [documents.py](backend/app/api/routes/documents.py#L28-L40) |
| `oversized_pdf_testclient (>1 MB)` | HTTP 413 Payload Too Large | HTTP 500 `Internal Server Error` (`raise_server_exceptions=False`) | **FAIL** | `AttributeError: module 'starlette.status' has no attribute 'HTTP_413_CONTENT_TOO_LARGE'` | [documents.py](backend/app/api/routes/documents.py#L38) |
| `temp_file_cleanup` | Zero leftover files in `.tmp_uploads` | `tmp_uploads_remaining: []` | **PASS** | — | [pdf_processor.py](backend/app/document_processing/pdf_processor.py#L130-L135) |
| `structured_extraction_check` | Extract structured DPR fields & validate schema | `app.extraction` has `public_symbols=[]`; no routes or models | **NOT TESTED** (unimplemented) | Placeholder `__init__.py` only | [extraction/\_\_init\_\_.py](backend/app/extraction/__init__.py) |
| `validation_rules_check` | Validate schedules, BOQ math, cross-doc, IRC/MoRTH | `app.validation` has `public_symbols=[]`; no routes or sample DPRs | **NOT TESTED** (unimplemented) | Placeholder `__init__.py` only | [validation/\_\_init\_\_.py](backend/app/validation/__init__.py) |
| `evidence_generation_check` | Link findings to page/table/drawing references | `app.evidence` has `public_symbols=[]` | **NOT TESTED** (unimplemented) | Placeholder `__init__.py` only | [evidence/\_\_init\_\_.py](backend/app/evidence/__init__.py) |
| `report_generation_check` | Generate structured review report | `app.reports` has `public_symbols=[]` | **NOT TESTED** (unimplemented) | Placeholder `__init__.py` only | [reports/\_\_init\_\_.py](backend/app/reports/__init__.py) |

---

## 3. Existing Automated Test Suite (`pytest`)

Command: `python -B -m pytest -p no:cacheprovider -v` in `backend/` → **6 passed, 1 failed in 4.67s** ([test_api.py](backend/tests/test_api.py)):

- `test_health_check` — **PASS**
- `test_process_valid_pdf_extracts_pages_and_text` — **PASS**
- `test_rejects_non_pdf_extension` — **PASS**
- `test_rejects_fake_pdf_magic_bytes` — **PASS**
- `test_rejects_corrupted_pdf` — **PASS**
- `test_rejects_empty_pdf` — **PASS**
- `test_rejects_oversized_pdf` — **FAIL** (`AttributeError: module 'starlette.status' has no attribute 'HTTP_413_CONTENT_TOO_LARGE'` at [documents.py](backend/app/api/routes/documents.py#L38))

---

## 4. QA Conclusion

1. **What is genuinely working?**
   - Uvicorn server startup, OpenAPI schema generation, CORS middleware (`http://localhost:5173`), and `GET /api/v1/health`.
   - `POST /api/v1/documents/process` for **valid digital-text PDFs** (accurate 1-indexed `page_number`, `text`, `char_count`, `total_characters`, `file_size_bytes`, filename sanitization, temp file cleanup) and rejection of empty, non-`.pdf`, fake-header, encrypted, whitespace-filename, unsupported-MIME, and corrupted PDFs.

2. **What is broken?**
   - **Oversized upload rejection (HTTP 413):** Crashes with HTTP 500 (`AttributeError` on `HTTP_413_CONTENT_TOO_LARGE` under installed `starlette 0.27.0`), and live >25 MB uploads read the entire body into RAM and timed out at 60s (`httpx.ReadTimeout`).
   - **Dependency alignment:** Installed `fastapi`, `uvicorn`, `python-multipart`, `pydantic-settings`, and `httpx` are all below the minimum versions declared in [requirements.txt](backend/requirements.txt).
   - **MIME parameter handling:** Rejects valid `application/pdf; charset=utf-8` headers.

3. **What is incomplete?**
   - **Document processing:** Scanned/image-only PDFs silently return empty strings (`char_count=0`, no OCR); tables are flattened into plain text; embedded images, CAD/engineering drawings, and PDF metadata/TOC are ignored.
   - **Core DPR Intelligence:** `app/extraction/`, `app/validation/`, `app/evidence/`, and `app/reports/` are empty placeholders; there is no database/persistence or multi-document project workflow.

4. **What must be fixed before frontend integration?**
   - Align the Python `.venv` with [requirements.txt](backend/requirements.txt) and fix `status.HTTP_413_CONTENT_TOO_LARGE` (use `413` or `HTTP_413_REQUEST_ENTITY_TOO_LARGE`) so `pytest` passes 7/7.
   - Stream upload size checks before buffering full files in memory and offload synchronous PyMuPDF extraction from the async event loop.
   - Add scanned-page detection/OCR and decide API contracts for validation findings, evidence, and reports (currently the frontend's validation section has no backend endpoints to call).

5. **Which APIs are ready for frontend consumption?**
   - **`GET /api/v1/health`** — Ready.
   - **`POST /api/v1/documents/process`** — Ready **only for basic digital-text PDF inspection** (<25 MB, exact `application/pdf` MIME); **not ready** for oversized-file error handling, scanned DPRs, structured extraction, or validation workflows.
