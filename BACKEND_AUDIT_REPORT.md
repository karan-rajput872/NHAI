# Backend Audit Report — DPR Intelligence (NHAI Innovation Hackathon 8.0)

**Audited Repository:** `NHAI/backend` (`commit 777edc3`)  
**Audit Date:** 2026-12-03  
**Backend Readiness Score:** **15 / 100**

---

## A. Executive Summary

The existing backend is an **early-stage FastAPI foundation** implementing only **health check reporting, PDF upload validation, and raw page-level text extraction** via PyMuPDF (`fitz`). None of the core DPR Intelligence capabilities—OCR for scanned PDFs, table/image/drawing parsing, structured DPR entity extraction, AI/LLM integration, cross-document validation, BOQ arithmetic checks, IRC/MoRTH compliance rules, evidence citation linking, persistence, or review report generation—are implemented.

Four of the six domain packages (`extraction`, `validation`, `evidence`, `reports`) contain only single-line placeholder docstrings in their `__init__.py` files.

Running the existing `pytest` suite in the active Python 3.12 environment yielded **6 passed, 1 failed**: `test_rejects_oversized_pdf` crashes with an `AttributeError` in [documents.py](backend/app/api/routes/documents.py#L38) because `status.HTTP_413_CONTENT_TOO_LARGE` is not defined in the installed `starlette==0.27.0` (`fastapi==0.104.1`), whereas [requirements.txt](backend/requirements.txt) specifies `fastapi>=0.115.0` and no `.venv` has been provisioned.

---

## B. Existing Architecture

### 1. Application Entry Point & Request Flow
- **Entry Point:** [main.py](backend/app/main.py#L11-L35) defines `create_app()` and exposes module-level `app = create_app()`.
- **Middleware:** Only `CORSMiddleware` is registered ([main.py](backend/app/main.py#L21-L27)) with `allow_origins=settings.cors_origin_list`, `allow_credentials=False`, `allow_methods=["GET", "POST", "OPTIONS"]`, and `allow_headers=["*"]`. No authentication, rate-limiting, request-ID tracing, or custom global exception middleware exists.
- **Router Mounting:** Mounts `health_router` ([health.py](backend/app/api/routes/health.py)) and `documents_router` ([documents.py](backend/app/api/routes/documents.py)) under `settings.api_v1_prefix` (`/api/v1`).
- **Execution Flow (`POST /api/v1/documents/process`):**
  1. `process_document()` ([documents.py](backend/app/api/routes/documents.py#L22-L52)) injects `Settings` via `Depends(get_settings)` and buffers the full uploaded file in memory (`await file.read()`).
  2. Calls synchronous `extract_pdf_text()` ([pdf_processor.py](backend/app/document_processing/pdf_processor.py#L65-L135)).
  3. `validate_upload_metadata()` validates filename, `.pdf` extension, MIME `content_type`, non-empty byte stream, max size, and `%PDF-` magic header.
  4. Bytes are written to a temporary `.pdf` file in `settings.resolved_temp_dir` via `tempfile.NamedTemporaryFile(..., delete=False)`.
  5. `fitz.open(temp_path)` verifies the file is unencrypted (`doc.needs_pass`) and has pages (`doc.page_count > 0`), then extracts `page.get_text("text")` per 1-indexed page.
  6. Temporary file is unlinked in `finally`, and `DocumentProcessResponse` is returned.

### 2. Dependencies, Persistence & External Services
- **Declared Dependencies** ([requirements.txt](backend/requirements.txt)): `fastapi>=0.115.0`, `uvicorn[standard]>=0.32.0`, `python-multipart>=0.0.12`, `pymupdf>=1.24.0`, `pdfplumber>=0.11.0`, `pydantic>=2.9.0`, `pydantic-settings>=2.6.0`, `pytest>=8.3.0`, `httpx>=0.27.0`. (`pdfplumber` is declared but unused.)
- **Database & Persistence:** **None.** No database driver, ORM, migrations, object storage, or in-memory store exists. While [.gitignore](.gitignore#L17-L21) ignores `*.db`, `*.sqlite`, `*.sqlite3`, and `backend/.tmp_uploads/`, all requests are stateless and uploaded files are deleted immediately after processing.
- **External Services & AI Integrations:** **None.** No LLM SDKs, OCR libraries, vector databases, or external API credentials exist in code or [.env.example](backend/.env.example).

---

## C. Module-by-Module Analysis

```text
backend/
├── .env.example
├── pytest.ini
├── requirements.txt
├── uvicorn_test.py                  # Stray test script (unused GET /)
├── uvicorn-test.log                 # Empty log artifact (0 bytes)
├── uvicorn-test-error.log           # Stray uvicorn startup log
├── app/
│   ├── __init__.py
│   ├── main.py                      # FastAPI entry point & CORS setup
│   ├── core/config.py               # Pydantic BaseSettings configuration
│   ├── api/routes/health.py         # GET /api/v1/health
│   ├── api/routes/documents.py      # POST /api/v1/documents/process
│   ├── models/document.py           # HealthResponse, PageText, DocumentProcessResponse
│   ├── document_processing/
│   │   └── pdf_processor.py         # Upload validation + PyMuPDF text extraction
│   ├── extraction/__init__.py       # Placeholder docstring only
│   ├── validation/__init__.py       # Placeholder docstring only
│   ├── evidence/__init__.py         # Placeholder docstring only
│   └── reports/__init__.py          # Placeholder docstring only
└── tests/
    └── test_api.py                  # 7 API tests via FastAPI TestClient
```

| File | Primary Symbols | Responsibility | Status |
| :--- | :--- | :--- | :--- |
| [main.py](backend/app/main.py) | `create_app`, `app` | FastAPI initialization, CORS, router mounting | **Implemented** (minimal) |
| [config.py](backend/app/core/config.py) | `Settings`, `get_settings` | Env config loading, CORS splitting, temp dir resolution | **Implemented** (no AI/DB config) |
| [health.py](backend/app/api/routes/health.py) | `health_check` | Health metadata endpoint | **Implemented** |
| [documents.py](backend/app/api/routes/documents.py) | `process_document` | PDF upload & error-to-HTTP mapping | **Implemented with bug** (`HTTP_413_CONTENT_TOO_LARGE` error; sync in async) |
| [document.py](backend/app/models/document.py) | `HealthResponse`, `PageText`, `DocumentProcessResponse` | API response schemas | **Implemented** (raw text only) |
| [pdf_processor.py](backend/app/document_processing/pdf_processor.py) | `validate_upload_metadata`, `extract_pdf_text`, `InvalidFileError`, `FileTooLargeError`, `PDFProcessingError` | File checks & native text extraction | **Partial** (no OCR, tables, images, drawings, or PDF metadata) |
| [extraction/\_\_init\_\_.py](backend/app/extraction/__init__.py) | — | Planned highway entity extraction | **Placeholder only** |
| [validation/\_\_init\_\_.py](backend/app/validation/__init__.py) | — | Planned cross-document validation engine | **Placeholder only** |
| [evidence/\_\_init\_\_.py](backend/app/evidence/__init__.py) | — | Planned evidence & citation linking | **Placeholder only** |
| [reports/\_\_init\_\_.py](backend/app/reports/__init__.py) | — | Planned review report generation | **Placeholder only** |
| [test_api.py](backend/tests/test_api.py) | 7 test functions | Health & PDF upload/extraction tests | **Partial (6 pass, 1 fail)** |
| [uvicorn_test.py](backend/uvicorn_test.py) | `create_app`, `home` | Unused standalone FastAPI snippet (`GET /`) | **Stray artifact** |

---

## D. Implemented Features

1. **Environment Configuration** ([config.py](backend/app/core/config.py#L8-L50)): Loads `app_name`, `app_version`, `app_env`, `api_v1_prefix`, `cors_origins`, `max_upload_size_mb`, and `temp_upload_dir` via `pydantic_settings.BaseSettings` and caches with `@lru_cache`.
2. **Health Check Endpoint** ([health.py](backend/app/api/routes/health.py#L12-L21)): Returns `status="ok"`, service name, version, environment, and UTC ISO-8601 timestamp.
3. **Upload Validation** (`validate_upload_metadata` in [pdf_processor.py](backend/app/document_processing/pdf_processor.py#L31-L62)):
   - Strips directory path (`Path(filename or "").name.strip()`) and requires `.pdf` extension.
   - Checks `content_type` against `ALLOWED_CONTENT_TYPES` (`application/pdf`, `application/x-pdf`, `application/octet-stream`).
   - Rejects empty files (`not file_bytes`).
   - Enforces `len(file_bytes) > max_size_bytes`.
   - Verifies `%PDF-` magic header (`file_bytes.lstrip().startswith(PDF_MAGIC_HEADER)`).
4. **Native Digital PDF Text Extraction** (`extract_pdf_text` in [pdf_processor.py](backend/app/document_processing/pdf_processor.py#L65-L135)):
   - Rejects password-protected PDFs (`doc.needs_pass`) and empty 0-page PDFs (`doc.page_count == 0`).
   - Extracts stripped text per 1-indexed page (`page.get_text("text")`), calculating per-page `char_count` and `total_characters`.
   - Maps `fitz.FileDataError`, `RuntimeError`, and `ValueError` to `PDFProcessingError` (HTTP 422).

---

## E. Partially Implemented Features

1. **PDF Document Processing** ([pdf_processor.py](backend/app/document_processing/pdf_processor.py)):
   - **Scanned PDF / OCR Support:** Missing. Image-only scanned pages silently yield `text=""` and `char_count=0` without detection or OCR fallback.
   - **Table Extraction:** Missing. `page.get_text("text")` flattens tabular cells into linear text, losing BOQ and schedule structure (`pdfplumber` is unused).
   - **Images & Engineering Drawings:** Missing. Embedded images, CAD vector graphics, alignment plans, cross-sections, and title blocks are ignored.
   - **Document Metadata & Structural References:** Missing. Only 1-indexed `page_number` and `char_count` are extracted; `doc.metadata`, TOC/bookmarks (`doc.get_toc()`), section headings, and bounding boxes are omitted.
   - **Upload Validation Edge Cases:** `content_type` validation is skipped if `content_type` is `None` or `""`; MIME types with parameters (e.g., `application/pdf; charset=utf-8`) fail exact string matching; `application/octet-stream` is permitted.
2. **Oversized File Handling** ([documents.py](backend/app/api/routes/documents.py#L28-L40)): Validation exists in `pdf_processor.py`, but `await file.read()` reads the entire upload into RAM before checking size, and the route crashes on Starlette 0.27.0 due to `HTTP_413_CONTENT_TOO_LARGE`.
3. **Evidence Traceability:** Only `document_name` and `page_number` are preserved in `DocumentProcessResponse`; no snippet offsets, bounding boxes, table/row pointers, or drawing references exist.

---

## F. Missing Features

1. **Structured DPR Information Extraction (`app/extraction/`):** No extraction of highway/NH number, project name, chainage limits, length, lane configuration, pavement design (CBR, MSA, crust composition), bridges/culverts/structures, traffic surveys, land acquisition/utility shifting, cost estimates, or BOQ items. No LLM prompts, NLP rules, or schema validation of extracted entities.
2. **Validation Engine (`app/validation/`):**
   - No completeness checks (mandatory DPR chapters, schedules, annexures).
   - No internal consistency checks (chainage range vs. project length, design speed vs. terrain).
   - No cross-document comparison (single-file endpoint with no project/multi-document grouping).
   - No technical schedule validation (Schedule A/B/C/D).
   - No BOQ arithmetic verification (`quantity * rate == amount`, subtotals, totals) or duplicate item detection.
   - No IRC/MoRTH compliance rules (e.g., IRC:37, IRC:58, IRC:SP:84/87, IRC:6).
3. **Evidence & Severity Engine (`app/evidence/`):** No finding schema, severity classification, automated observation generation, or source-evidence citation objects.
4. **Report Generation (`app/reports/`):** No structured JSON/PDF/DOCX/Excel review report generation.
5. **Persistence, Multi-Document Sessions & Security:** No database, background job processing for large DPRs, authentication, or authorization.

---

## G. API Endpoint Documentation

Base URL prefix: `/api/v1` (from `Settings.api_v1_prefix` in [config.py](backend/app/core/config.py#L14)).

| Method | URL | Purpose | Request Params / Body | Response Structure | Auth | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/health` | Service health check | None | `HealthResponse`: `{status, service, version, environment, timestamp}` | None | **Working** ([health.py](backend/app/api/routes/health.py#L12-L21)) |
| `POST` | `/api/v1/documents/process` | Upload PDF and extract page text | `multipart/form-data` with `file: UploadFile` | `DocumentProcessResponse`: `{document_name, file_size_bytes, page_count, total_characters, pages: [{page_number, text, char_count}], processed_at}` | None | **Working for valid/empty/corrupt PDFs; fails (500) on oversized PDFs under Starlette 0.27.0** ([documents.py](backend/app/api/routes/documents.py#L17-L52)) |

*(Note: FastAPI also serves default `/openapi.json`, `/docs`, and `/redoc`. Stray file [uvicorn_test.py](backend/uvicorn_test.py) defines an unused `GET /` route.)*

---

## H. Database and Data Models

- **Database:** None configured or implemented.
- **Implemented Pydantic Schemas** ([document.py](backend/app/models/document.py)):
  - `HealthResponse` (lines 6–13): `status: str`, `service: str`, `version: str`, `environment: str`, `timestamp: str`
  - `PageText` (lines 16–21): `page_number: int (ge=1)`, `text: str`, `char_count: int (ge=0)`
  - `DocumentProcessResponse` (lines 24–32): `document_name: str`, `file_size_bytes: int (ge=1)`, `page_count: int (ge=1)`, `total_characters: int (ge=0)`, `pages: list[PageText]`, `processed_at: str`
- **Missing Domain Models:** `Project` / `DPRSubmission`, `DocumentMetadata`, `ExtractedTable`, `DPRFields`, `BOQItem`, `ValidationFinding`, `EvidenceCitation`, and `ReviewReport`.

---

## I. Testing Results

Executed in `backend` via `python -B -m pytest -p no:cacheprovider -v`:

- **Environment:** Python `3.12.10`, `pytest 9.1.1`, `fastapi 0.104.1`, `starlette 0.27.0`, `pydantic 2.13.4`, `pydantic-settings 2.1.0`, `PyMuPDF 1.27.2.3`, `pdfplumber 0.11.9`, `httpx 0.25.2`, `python-multipart 0.0.6`.
- **Result:** **6 passed, 1 failed** in `5.76s` ([test_api.py](backend/tests/test_api.py)).
  - `test_health_check` — **PASSED**
  - `test_process_valid_pdf_extracts_pages_and_text` — **PASSED**
  - `test_rejects_non_pdf_extension` — **PASSED**
  - `test_rejects_fake_pdf_magic_bytes` — **PASSED**
  - `test_rejects_corrupted_pdf` — **PASSED**
  - `test_rejects_empty_pdf` — **PASSED**
  - `test_rejects_oversized_pdf` — **FAILED**:
    ```text
    AttributeError: module 'starlette.status' has no attribute 'HTTP_413_CONTENT_TOO_LARGE'.
    Did you mean: 'HTTP_413_REQUEST_ENTITY_TOO_LARGE'?
    ```
    (Raised at `app/api/routes/documents.py:38`.)
- **Untested Modules & Edge Cases:** `doc.needs_pass` (encrypted PDF), `doc.page_count == 0`, invalid `content_type` with `.pdf` extension, `None`/empty `content_type`, `application/octet-stream`, path-traversal filenames, scanned/image-only PDFs, `Settings` `.env` loading, and temp file cleanup verification.

---

## J. Bugs, Risks and Technical Debt

1. **Oversized Upload Runtime Crash (`HTTP_413_CONTENT_TOO_LARGE`)** — [documents.py](backend/app/api/routes/documents.py#L38): Crashes on Starlette `0.27.0` (`fastapi==0.104.1`), caused by version mismatch between the local Python environment and [requirements.txt](backend/requirements.txt) (`fastapi>=0.115.0`).
2. **Unbounded Memory Read Before Size Validation** — [documents.py](backend/app/api/routes/documents.py#L28): `await file.read()` buffers the entire upload into RAM before `max_size_bytes` is checked, creating an OOM/DoS vector.
3. **Event-Loop Blocking** — [documents.py](backend/app/api/routes/documents.py#L22-L35): `process_document` is `async def` and executes synchronous CPU-bound PyMuPDF extraction directly on the event loop instead of offloading to a threadpool.
4. **Silent Failure on Scanned DPRs** — [pdf_processor.py](backend/app/document_processing/pdf_processor.py#L104-L113): Returns blank strings (`char_count=0`) without flagging scanned pages or invoking OCR.
5. **MIME Validation Gaps** — [pdf_processor.py](backend/app/document_processing/pdf_processor.py#L45-L48): Skipped when `content_type` is `None`/`""`; rejects valid parameterized headers (`application/pdf; charset=utf-8`); accepts `application/octet-stream`.
6. **CWD-Dependent `.env` Loading & Size Formatting Edge Case** — [config.py](backend/app/core/config.py#L16-L23) resolves `.env` relative to the current working directory rather than `backend/.env` and lacks `gt=0` validation on `max_upload_size_mb`; [pdf_processor.py](backend/app/document_processing/pdf_processor.py#L54) integer-divides `max_size_bytes // (1024 * 1024)` (would report `0 MB` for limits under 1 MiB).
7. **Silent Temp-File Cleanup Failure** — [pdf_processor.py](backend/app/document_processing/pdf_processor.py#L130-L135): Ignores `OSError` on `os.unlink`, which can leave orphaned files in `.tmp_uploads/` if locked.
8. **Repository Hygiene & Unused Dependency:** `pdfplumber>=0.11.0` in [requirements.txt](backend/requirements.txt#L5) is unused; stray files [uvicorn_test.py](backend/uvicorn_test.py), [uvicorn-test.log](backend/uvicorn-test.log), and [uvicorn-test-error.log](backend/uvicorn-test-error.log) are committed in `backend/`.

---

## K. Recommended Improvements

1. Create a project `.venv` matching [requirements.txt](backend/requirements.txt) and replace `HTTP_413_CONTENT_TOO_LARGE` with `413` / `HTTP_413_REQUEST_ENTITY_TOO_LARGE` (or enforce compatible FastAPI/Starlette versions).
2. Stream uploads in chunks up to `max_upload_size_bytes` and run PDF parsing via sync `def` or `run_in_threadpool`.
3. Upgrade PDF ingestion to detect scanned pages, apply OCR fallback, extract structured tables (`pdfplumber`), and capture `doc.metadata`, TOC/sections, and bounding-box coordinates.
4. Add SQLite/PostgreSQL persistence for projects, multi-volume DPR documents, extracted fields, findings, and generated reports.
5. Implement a hybrid validation pipeline combining deterministic checks (BOQ math, chainage math, IRC/MoRTH thresholds) with schema-validated LLM extraction and mandatory page/table evidence citations.

---

## L. Backend Readiness Score

**15 / 100**

Basic FastAPI scaffolding, settings, health check, and native digital PDF text extraction are in place, but 1 of 7 tests fails in the active environment and none of the core AI/validation/evidence/reporting modules are implemented.

---

## Prioritized Task Roadmap

### P0 — Critical
1. **Resolve 413 status code crash & environment mismatch** in [documents.py](backend/app/api/routes/documents.py#L38) and provision `.venv` from [requirements.txt](backend/requirements.txt).
2. **Eliminate upload OOM & event-loop blocking** in [documents.py](backend/app/api/routes/documents.py#L22-L35) using chunked size-bounded streaming and threadpool execution.
3. **Add persistence & domain schemas** (`app/models/`, SQLite/PostgreSQL layer) for Projects/DPRs, Documents, Pages, Tables, ExtractedEntities, ValidationFindings, and EvidenceCitations.
4. **Upgrade PDF ingestion** in [pdf_processor.py](backend/app/document_processing/pdf_processor.py) with scanned-page detection, OCR fallback, `pdfplumber` table extraction, and PDF metadata/TOC capture.

### P1 — High Priority
5. **Implement structured DPR extraction (`app/extraction/`)** for project metadata, chainages, road geometry, pavement design, structures, traffic, schedules, and BOQ tables with Pydantic validation.
6. **Implement validation engine (`app/validation/`)** covering completeness checks, internal/cross-document consistency, BOQ arithmetic & duplicate detection, technical schedule validation, and IRC/MoRTH compliance rules.
7. **Implement evidence & severity engine (`app/evidence/`)** linking every finding to `document_id`, `page_number`, table/row, and snippet/coordinates with severity classification (`Critical`, `High`, `Medium`, `Low`).
8. **Build multi-document workflow APIs** for project creation, multi-PDF upload, processing status, extracted summary, and findings retrieval.

### P2 — Medium Priority
9. **Implement report generation (`app/reports/`)** for JSON, PDF/DOCX executive audit reports, and Excel/CSV BOQ audit exports.
10. **Harden configuration, logging & hygiene**: anchor `.env` path in [config.py](backend/app/core/config.py#L19-L23), normalize MIME parameters, add structured logging/error handlers, and remove stray `uvicorn_test.py` / log files.
11. **Expand test coverage** for encrypted/0-page/scanned PDFs, table extraction, BOQ math, cross-document mismatches, IRC rule checks, and mocked LLM extraction.

### P3 — Future Improvements
12. **Engineering drawing & CAD/image analysis** via Vision-LLM/layout models for alignment plans, typical cross-sections, and GAD drawings.
13. **Background job queue & RAG indexing** for 500+ page multi-volume DPRs and semantic cross-referencing against IRC/MoRTH standards.
14. **Authentication, RBAC & audit logging** (JWT/OAuth2, rate limiting, reviewer sign-off trail).
