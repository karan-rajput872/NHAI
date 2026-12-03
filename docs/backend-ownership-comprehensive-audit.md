# DPR Intelligence — Comprehensive Backend Ownership Audit

**Audit Date:** 2026-12-03  
**Scope:** Audit-only inspection of `backend/` (Stages 1–6, dependencies, persistence, APIs, OCR, extraction, validation, observations, reporting, tests, deployment readiness, and AI/engineering quality). Zero source files, database records, or dependencies were modified.

---

## 1. Repository and Git Baseline

- **Repository Root:** `C:\Users\KIIT\OneDrive\Documents\DPR-Intelligence`
- **Branch & Latest Commit:** `main` at `cbc7de0` (*"Implement Stages 2-6: persistence, P0 hardening, extraction, validation, observations, and reporting"*)
- **Working Tree Status:**
  - Frontend integration changes and frontend docs are modified/untracked in `frontend/` and `docs/` (`docs/frontend-integration-audit.md`, `docs/frontend-api-integration.md`, `docs/frontend-testing-report.md`, `docs/final-product-readiness.md`).
  - Backend source under `backend/app/` and `backend/tests/` is clean relative to `cbc7de0`.
  - Untracked/runtime artifacts present in `backend/`: `backend/direct_uvicorn_test.py`, `backend/uvicorn_test.py`, `backend/*.log`, `backend/data/dpr_intelligence.db`, and **26 leftover files** in `backend/.tmp_uploads/` (`*.tmp`, `*.pdf`).

---

## 2. Backend Architecture Overview

- **Framework & Entrypoint:** FastAPI (`backend/app/main.py`, `create_app()`) with lifespan `init_db()` table creation and `CORSMiddleware`.
- **Layers:**
  - **API Routes (`backend/app/api/routes/`):** `health.py`, `documents.py`, `extraction.py`, `validation.py`, `observations.py`, `reports.py` mounted under `/api/v1`.
  - **Core (`backend/app/core/`):** Pydantic `BaseSettings` (`config.py`), SQLAlchemy 2.x engine/session + SQLite FK PRAGMA (`database.py`).
  - **Ingestion & PDF Processing (`backend/app/document_processing/`):** `pdf_processor.py` (PyMuPDF text extraction + bounded upload streaming), `table_extractor.py` (`pdfplumber` table extraction).
  - **Storage (`backend/app/services/storage_service.py`):** UUID-named private PDF storage under `data/uploads/` with path-traversal guard and atomic `os.replace`.
  - **Stage 3 Extraction (`backend/app/extraction/`, `extraction_service.py`):** Deterministic regex/label page-text extractor (`text_extractor.py`), table-header extractor (`table_extractor.py`), normalizers (`normalizers.py`).
  - **Stage 4 Validation (`backend/app/validation/`):** `RuleRegistry` running 9 deterministic rules (`VAL-CH-001`, `VAL-CH-002`, `VAL-GEO-001`, `VAL-PAV-001`, `VAL-STR-001`, `VAL-BOQ-001`, `VAL-BOQ-002`, `VAL-COST-001`, `VAL-REQ-001`).
  - **Stage 5 Observations (`backend/app/observations/`):** `observation_service.py`, `evidence_builder.py`, `severity_classifier.py`, `observation_factory.py`, `templates.py`. (Note: `backend/app/evidence/__init__.py` is an empty unused package.)
  - **Stage 6 Reporting (`backend/app/reports/`):** `assembler.py`, `pdf_renderer.py` (ReportLab), `docx_renderer.py` (python-docx), `excel_renderer.py` (openpyxl), `report_service.py`.

---

## 3. Ten-Responsibility Completion Matrix

| Area | Responsibility | Classification | Key Evidence & Summary |
| :--- | :--- | :--- | :--- |
| **A** | Backend bugs & dependencies | **PARTIALLY COMPLETE** | Clean `requirements.txt`, but `fitz` deprecation warning, missing `expose_headers=["Content-Disposition"]` in CORS (`main.py`), no SQLite WAL/busy_timeout, 26 stale files in `.tmp_uploads/`. |
| **B** | Database & file persistence | **PARTIALLY COMPLETE** | SQLite FKs + `ondelete="CASCADE"` + atomic file writes verified (`database.py`, `storage_service.py`), but no Alembic migrations, no `projects` table, and local disk/SQLite are unsuitable for ephemeral cloud hosting. |
| **C** | Project & document APIs | **PARTIALLY COMPLETE** | All 25 document/extraction/validation/observation/report endpoints work and match `frontend/src/services/api.ts`; **however**, no `/api/v1/projects` API or project entity exists. |
| **D** | PDF extraction & OCR | **NOT IMPLEMENTED** (OCR) / **VERIFIED COMPLETE** (embedded text) | `pdf_processor.py` extracts embedded text via PyMuPDF and sets `needs_ocr = is_empty and has_images`, but **no OCR engine exists** in code or `requirements.txt`. |
| **E** | Structured DPR extraction | **PARTIALLY COMPLETE** | Deterministic regex/table extraction works on clean synthetic/digital text (`text_extractor.py`, `table_extractor.py`), but lacks AI/NLP fallback, struggles with multi-line/non-standard layouts (e.g., `2 x 7.0 m`), and has not been tested on real NHAI DPR PDFs. |
| **F** | Cross-document validation | **PARTIALLY COMPLETE** | Multi-document comparison works via explicit `related_document_ids` (`validation_service.py`), but lacks entity matching across varied naming conventions and relies on manual document-ID selection. |
| **G** | BOQ & technical compliance | **PARTIALLY COMPLETE** | 9 deterministic rules (`VAL-CH-001`..`VAL-REQ-001`) work accurately for explicit checks; `VAL-REQ-001` requires caller-supplied clauses (no built-in IRC/MoRTH rule pack); `CostEstimateConsistencyRule` does not convert mixed Lakh/Crore sums. |
| **H** | Evidence & severity generation | **VERIFIED COMPLETE** | Full provenance (`evidence_builder.py`), conservative triage (`severity_classifier.py`), missing-evidence handling, and deterministic outputs verified. |
| **I** | Review & reporting APIs | **VERIFIED COMPLETE** | Idempotent observation generation preserving reviewed items (`observation_service.py`), state-machine transitions, PDF/DOCX/XLSX generation with formula sanitization and DB immutability verified. |
| **J** | Testing & API verification | **PARTIALLY COMPLETE** | **35/35** synthetic/unit/integration tests pass (`pytest -v`), **but** zero tests exist for OCR, real-world multi-hundred-page NHAI DPR PDFs, scanned/rotated/Hindi PDFs, Postgres/production DB, or CORS/deployment config. |

---

## 4. Endpoint Inventory (25 Registered Routes under `/api/v1`)

Verified via `app.openapi()['paths']`:

- **Health:** `GET /api/v1/health` (`health.py`) — **Note:** returns static settings metadata; does not probe DB (`SELECT 1`) or disk writability.
- **Documents (`documents.py`):**
  - `POST /api/v1/documents` (bounded upload + PyMuPDF + pdfplumber + SQLite persistence)
  - `POST /api/v1/documents/process` (Stage 1 stateless extraction)
  - `GET /api/v1/documents` (pagination, search, `document_type`, `status`, sorting)
  - `GET /api/v1/documents/{document_id}`
  - `GET /api/v1/documents/{document_id}/status`
  - `GET /api/v1/documents/{document_id}/pages`
  - `GET /api/v1/documents/{document_id}/pages/{page_number}`
  - `GET /api/v1/documents/{document_id}/tables`
  - `DELETE /api/v1/documents/{document_id}` (storage file + DB cascade delete)
- **Extraction (`extraction.py`):** `POST .../extract`, `GET .../extraction`, `GET .../extraction/summary`, `GET .../extraction/{entity_id}`
- **Validation (`validation.py`):** `POST .../validate`, `GET .../validations`, `GET .../validations/summary`, `GET .../validations/{validation_id}`
- **Observations (`observations.py`):** `POST .../observations/generate`, `GET .../observations`, `GET .../observations/summary`, `GET .../observations/{observation_id}`, `GET .../observations/{observation_id}/evidence`, `POST .../observations/{observation_id}/review`
- **Reports (`reports.py`):** `GET .../reports/pdf`, `GET .../reports/docx`, `GET .../reports/excel` (all support `severity`, `observation_status`, `observation_category` filters)

**Gap (`NOT IMPLEMENTED`):** No `/api/v1/projects` CRUD endpoints exist.

---

## 5. Database and Persistence Audit

- **Models (`backend/app/models/`):** `DocumentRecord`, `DocumentPageRecord`, `DocumentTableRecord`, `ExtractedEntityRecord`, `ValidationResultRecord`, `ReviewObservationRecord`, `ObservationEvidenceRecord`.
- **Foreign Keys & Cascades (`VERIFIED COMPLETE`):** `PRAGMA foreign_keys=ON` enabled on SQLite connect (`database.py:14-21`); parent relationships define `cascade="all, delete-orphan"` and `passive_deletes=True`; child tables define `ondelete="CASCADE"` or `ondelete="SET NULL"`.
- **File Storage (`VERIFIED COMPLETE` locally / `BLOCKED` for stateless cloud):** `storage_service.py` enforces UUID filenames, `resolve_safe_storage_path()` traversal guard, and atomic `os.replace()`.
- **Findings / Gaps:**
  1. **No Schema Migrations (`NOT IMPLEMENTED`):** `init_db()` uses `Base.metadata.create_all()`; no Alembic setup exists.
  2. **Stale Temp Files (`PARTIALLY COMPLETE`):** `backend/.tmp_uploads/` currently contains 26 leftover `.tmp`/`.pdf` files from earlier runs/locks despite `safe_unlink()` in `pdf_processor.py:83-96` (3 retries × 50ms can lose races on Windows or abrupt process termination).
  3. **Re-extraction Breaks Entity FKs (`PARTIALLY COMPLETE`):** `run_document_extraction()` deletes and recreates `ExtractedEntityRecord` rows with new UUIDs, causing `source_entity_id` on prior `ObservationEvidenceRecord` rows to become `NULL` via `ondelete="SET NULL"` until validation + observation generation are re-run.
  4. **Concurrency (`PARTIALLY COMPLETE`):** SQLite engine (`database.py:24-33`) lacks `PRAGMA journal_mode=WAL` and `PRAGMA busy_timeout` for concurrent upload/write requests.

---

## 6. OCR Capability Assessment

- **Classification:** **NOT IMPLEMENTED**
- **Evidence:**
  - `backend/requirements.txt` contains `pymupdf>=1.24.0` and `pdfplumber>=0.11.0`, and **zero OCR dependencies** (no `pytesseract`, `easyocr`, `paddleocr`, `pdf2image`, or cloud OCR SDK).
  - `extract_pages_from_path()` (`pdf_processor.py:213-229`) only calls `page.get_text("text")`. When `char_count == 0` and `len(page.get_images(full=False)) > 0`, it sets `needs_ocr = True` and `extraction_status = "empty"`.
  - `extraction_service.py:111-114` emits a warning: `"N page(s) require OCR; scanned content was not extracted."`
- **Impact Matrix:**
  - Digitally generated PDFs: **Supported** (`pymupdf` + `pdfplumber`).
  - Scanned PDFs / image-only pages / tables embedded as images / rotated scans / low-resolution scans / Hindi (Devanagari) scans: **Unsupported** (return empty text and zero tables).
  - Mixed text + scanned pages: Only the digital text layer is extracted; rasterized content is skipped.

---

## 7. Extraction Accuracy and Limitations (`backend/app/extraction/`)

- **Mechanism:** 100% deterministic regex (`text_extractor.py`) and keyword-matched table headers (`table_extractor.py`). Zero AI/LLM extraction.
- **Concrete Limitations Observed:**
  1. **Rigid Chainage Format:** `CHAINAGE_POINT_RE` (`text_extractor.py:20-23`) requires `\d{1,4}\+\d{3}`; decimal chainages (`Km 12.5`) or 2-digit offsets (`12+50`) are ignored.
  2. **Compound Geometry Values:** `GEOMETRY_PATTERNS` (`text_extractor.py:88-96`) expect `<label> <number> <unit>` — e.g., `Carriageway Width: 2 x 7.0 m` (observed during our live smoke test) does not match `carriageway_width` because `2 x ` precedes `7.0 m`.
  3. **English-Only Header/Label Matching:** Table extraction (`_find_col` in `table_extractor.py:21-26`) only matches English column keywords (`item no`, `description`, `quantity`, `rate`, `amount`, etc.).
  4. **Real-World DPR Validation (`NEEDS REAL-WORLD VERIFICATION`):** Extraction precision/recall has only been verified on synthetic test PDFs, not actual multi-volume NHAI DPR PDFs.

---

## 8. Validation and BOQ Rule Audit (`backend/app/validation/`)

- **Implemented Rules (9 total in `build_default_registry()`, `validation_service.py:44-58`):**
  - `VAL-CH-001` (`ChainageRangeConsistencyRule`), `VAL-CH-002` (`StructureChainageConsistencyRule`)
  - `VAL-GEO-001` (`RoadGeometryConsistencyRule`), `VAL-PAV-001` (`PavementThicknessConsistencyRule`)
  - `VAL-STR-001` (`StructureDimensionConsistencyRule`), `VAL-BOQ-001` (`BOQConsistencyRule`), `VAL-BOQ-002` (`BOQArithmeticRule`)
  - `VAL-COST-001` (`CostEstimateConsistencyRule`), `VAL-REQ-001` (`ExplicitEngineeringRequirementRule`)
- **Findings:**
  - `RuleRegistry.run_all()` (`registry.py:20-46`) safely isolates rule exceptions as `ERROR` status.
  - `BOQArithmeticRule` (`VAL-BOQ-002`) uses `Decimal` arithmetic cleanly.
  - **Mixed Currency Scale Gap (`PARTIALLY COMPLETE`):** `CostEstimateConsistencyRule` (`cost_rules.py:102-145`) checks component sum vs grand total only when units match identically (`INR_crore` vs `INR_lakh` triggers `REVIEW_REQUIRED` instead of normalizing `1 Crore = 100 Lakhs`).
  - **No Built-In IRC/MoRTH Rule Pack (`PARTIALLY COMPLETE`):** `VAL-REQ-001` only evaluates caller-provided `explicit_requirements`; `frontend/src/components/ValidationDashboard.tsx` does not yet pass `explicit_requirements`, so `VAL-REQ-001` defaults to `NOT_EVALUATED` in UI runs.
  - **Important Unimplemented Engineering Checks (`NOT IMPLEMENTED`):** No checks for traffic/MSA vs pavement crust adequacy (IRC:37/IRC:58), hydraulic/clear-waterway adequacy of bridges/culverts, horizontal/vertical curve sight distance & gradient checks, or SOR (Schedule of Rates) rate benchmarking.

---

## 9. Evidence and Severity Audit (`backend/app/observations/`)

- **Classification:** **VERIFIED COMPLETE**
- **Evidence:**
  - `evidence_builder.py` constructs `ObservationEvidenceRecord` items from persisted `ExtractedEntityRecord` / `source_references` with `document_id`, `page_number`, `source_table_id`, `source_row_index`, `raw_value`, `normalized_value`, and `source_text`. Missing references produce explicit `evidence_type="missing_evidence"` and downgrade completeness to `"incomplete"`.
  - `severity_classifier.py` deterministically assigns `CRITICAL`, `MAJOR`, `MINOR`, or `ADVISORY` with explicit `POLICY_VERSION = "1.0.0"` and `requires_officer_review = True`.

---

## 10. Reporting API Audit (`backend/app/reports/`)

- **Classification:** **VERIFIED COMPLETE** (with 1 CORS header gap for cross-origin browser downloads)
- **Evidence:**
  - `report_service.py` maps `pdf` -> `application/pdf`, `docx` -> `application/vnd.openxmlformats-officedocument.wordprocessingml.document`, `excel` -> `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`, and sanitizes download filenames (`sanitize_download_stem`).
  - `test_stage6_reports.py` verifies Excel formula-injection sanitization, non-empty PDF/DOCX/XLSX generation, filter support, and zero DB mutations during report generation.
  - **Cross-Origin Bug (`PARTIALLY COMPLETE`):** `CORSMiddleware` in `main.py:35-41` omits `expose_headers=["Content-Disposition"]`, so cross-origin browsers (e.g., Vercel frontend -> hosted backend) cannot read the server-generated filename header.

---

## 11. Test Coverage and Actual Test Results

- **Actual Run (`cd backend; .\.venv\Scripts\python.exe -m pytest -v`):**
  - **35 passed, 0 failed, 0 skipped, 2 warnings in 40.51s** (`Python 3.11.17`, `pytest 9.2.0`).
  - Warnings: `PyMuPDF` `fitz` deprecation warning (in `test` fixtures/scripts or imports) and `starlette.testclient` `httpx` deprecation warning.
- **Missing Test Coverage (`NOT IMPLEMENTED` / `NEEDS REAL-WORLD VERIFICATION`):**
  - OCR / scanned / rotated / low-res / Hindi PDFs (OCR itself is not implemented).
  - Real-world NHAI DPR PDFs (multi-hundred-page volumes, complex merged-cell BOQ tables).
  - Large-file memory/timeout stress tests (>25 MB / 200+ pages).
  - Cross-origin CORS preflight + `Content-Disposition` header exposure tests.
  - PostgreSQL / non-SQLite integration tests.

---

## 12. Production Deployment Readiness (`BLOCKED`)

- **Production FastAPI URL:** None provisioned; frontend `.env.example` points to `http://127.0.0.1:8000/api/v1`.
- **Hosting Blockers:**
  1. **Ephemeral Filesystem & SQLite:** Default `DATABASE_URL=sqlite:///./data/dpr_intelligence.db` and `UPLOAD_STORAGE_DIR=data/uploads` (`config.py:23-24`) lose all uploaded PDFs and database state on container restarts/redeploys on PaaS hosts (Render, Railway, Cloud Run, Fly.io) unless backed by managed PostgreSQL + object storage (S3/GCS) or a persistent volume.
  2. **CORS Configuration:** Default `CORS_ORIGINS` only allows `localhost:5173` and `127.0.0.1:5173`, and `expose_headers=["Content-Disposition"]` is missing (`main.py:35-41`).
  3. **Synchronous Request-Bound Processing:** `POST /documents` runs full PyMuPDF + `pdfplumber` extraction inline in the HTTP request (`documents.py:81-90`), risking 30s–60s gateway timeouts on large DPR PDFs behind reverse proxies.
  4. **Health Check:** `/api/v1/health` (`health.py:13-21`) does not check DB connectivity.

---

## 13. Security and Performance Findings

- **Security (`VERIFIED COMPLETE` for upload/path/XSS-formula guards; `NOT IMPLEMENTED` for Auth):**
  - Bounded upload streaming (`64 KB` chunks, `25 MB` default cap), PDF magic-byte check (`%PDF-`), MIME normalization, encrypted PDF rejection, UUID storage names, `resolve_safe_storage_path()` traversal guard, and Excel formula-injection sanitization are implemented.
  - **Gap:** Zero authentication/authorization (no JWT/API-key/RBAC) — anyone reaching `/api/v1` can upload, read, review, or delete any document.
- **Performance:**
  - `pdfplumber` table extraction across large multi-hundred-page PDFs is CPU- and memory-intensive and executes synchronously inside `POST /documents`.

---

## 14. Prioritized Gaps and Risks

1. **P0 — No OCR Engine (`NOT IMPLEMENTED`):** Real NHAI DPRs frequently contain scanned annexures, drawings, and signed schedules; currently `needs_ocr=True` pages yield zero text/entities.
2. **P0 — Production Persistence & Hosting Architecture (`BLOCKED`):** SQLite + local disk uploads + missing `expose_headers=["Content-Disposition"]` + missing DB health check + no auth block safe external cloud deployment.
3. **P1 — Extraction & Real-World DPR Robustness (`NEEDS REAL-WORLD VERIFICATION`):** Compound dimensions (`2 x 7.0 m`), decimal chainages, mixed Lakh/Crore cost summation, and real NHAI DPR PDF validation are untested/incomplete.
4. **P1 — No Project Grouping / `/api/v1/projects` (`NOT IMPLEMENTED`):** Multi-volume DPRs must be manually linked per validation call via `related_document_ids`.
5. **P2 — Startup / Temp Hygiene:** 26 leftover files in `.tmp_uploads/`, no startup temp cleanup, and `backend/direct_uvicorn_test.py` / `*.log` clutter in `backend/`.

---

## 15. Recommended Implementation Roadmap

1. **Task 1 (P0): Implement Real OCR Pipeline for `needs_ocr` Pages** (PyMuPDF page rasterization + Tesseract / `pytesseract` or Vision OCR fallback with configurable DPI & `eng+hin` language support).
2. **Task 2 (P0): Production Deployment Hardening** (Add `expose_headers=["Content-Disposition"]` in `main.py`, DB `SELECT 1` probe in `/api/v1/health`, SQLite WAL + startup `.tmp_uploads` sweep, Postgres compatibility verification, and `Procfile`/`Dockerfile` + env docs).
3. **Task 3 (P1): Real-World DPR Extraction & Currency/Geometry Improvements** (Support compound geometry expressions like `2 x 7.0 m`, Lakh↔Crore normalization in `VAL-COST-001`, and benchmark against real NHAI DPR PDFs).
