# Full-Stack Integration Gap Report — NHAI DPR SENTRY

**Audited Codebases:** `NHAI/backend` & `NHAI/frontend` (`commit 777edc3`)  
**Date:** 2026-12-03

---

## A. Backend vs Frontend Feature Matrix

| Capability | Backend Status | Frontend Status | Integration Status |
| :--- | :--- | :--- | :--- |
| Service Health Check | Implemented (`GET /api/v1/health`) | Implemented (`fetchHealth()`, header & sidebar indicator) | **Integrated (1:1)** |
| Single-PDF Upload & Digital Text Extraction | Implemented (`POST /api/v1/documents/process`) | Implemented (`UploadSection.tsx`, `ProcessingStatus.tsx`) | **Integrated (1:1)** *(with 413/error-shape edge bugs)* |
| Scanned PDF Detection & OCR | Missing | Displays `[No extractable text found on this page]` fallback | **Unimplemented on both sides** |
| Table & BOQ Structure Parsing | Missing (`pdfplumber` unused) | Missing (renders flattened `<pre>` text) | **Unimplemented on both sides** |
| Engineering Drawing / Image Analysis | Missing | Missing | **Unimplemented on both sides** |
| DPR Project Creation & Multi-Volume Grouping | Missing (stateless) | Missing (session-only `processedDocs[]`) | **Unimplemented on both sides** |
| Async Job / Multi-Stage Processing Status | Missing (blocking sync call) | Missing (binary `isUploading` spinner only) | **Unimplemented on both sides** |
| Structured Highway Entity Extraction | Placeholder (`app/extraction/__init__.py`) | Missing | **Unimplemented on both sides** |
| Cross-Doc, BOQ & IRC/MoRTH Validation | Placeholder (`app/validation/__init__.py`) | Placeholder (`ValidationPlaceholder.tsx`) | **Placeholder on both sides** |
| Evidence Citations & PDF Page Highlighting | Placeholder (`app/evidence/__init__.py`) | Partial (`page_number` label on raw text only; no PDF viewer) | **Gap (no citation schema or file stream endpoint)** |
| Engineer Review & Approval Workflow | Missing | Missing | **Unimplemented on both sides** |
| Appraisal Report Generation & Export | Placeholder (`app/reports/__init__.py`) | Missing | **Unimplemented on both sides** |
| Authentication / RBAC | Missing | Missing | **Unimplemented on both sides** |

---

## B. API Integration Gap Report

### 1. Currently Connected Endpoints (Preserve As-Is)
- **`GET /api/v1/health`** ([health.py](backend/app/api/routes/health.py)) ↔ `fetchHealth()` ([api.ts](frontend/src/services/api.ts#L7-L13))
  - Schemas (`HealthResponse` ↔ `HealthStatus`) match 1:1.
- **`POST /api/v1/documents/process`** ([documents.py](backend/app/api/routes/documents.py)) ↔ `processDocument(file)` ([api.ts](frontend/src/services/api.ts#L15-L40))
  - Request (`FormData` field `file`) and success response (`DocumentProcessResponse` ↔ `DocumentProcessResponse`, `PageText` ↔ `PageText`) match 1:1.

### 2. Backend APIs With No Frontend Implementation
- None of the functional backend endpoints are unconsumed (only FastAPI's built-in `/docs`, `/redoc`, `/openapi.json` and stray [uvicorn_test.py](backend/uvicorn_test.py) are unused by the frontend).

### 3. Mock Data Usage in Frontend
- **None.** No frontend component uses mock datasets or simulated validation outputs; [ValidationPlaceholder.tsx](frontend/src/components/ValidationPlaceholder.tsx) is a static notice card.

### 4. Schema, Type & Contract Mismatches
1. **Error `detail` Shape Mismatch:** [api.ts](frontend/src/services/api.ts#L29-L31) casts error responses as `{ detail?: string }`, whereas FastAPI returns `detail` as an **array of Pydantic error objects** on HTTP 422.
2. **Oversized Upload Crash (HTTP 413 → HTTP 500):** Client enforces `25 MB` ([UploadSection.tsx](frontend/src/components/UploadSection.tsx#L11)), matching `.env.example`, so normal UI flows avoid triggering the backend bug. However, if backend `MAX_UPLOAD_SIZE_MB` is lowered or bypassed, [documents.py](backend/app/api/routes/documents.py#L38) crashes with `AttributeError` (`HTTP_413_CONTENT_TOO_LARGE` on Starlette `0.27.0`), returning plain-text `500 Internal Server Error` and hitting the fallback error path in `api.ts`.
3. **Hardcoded Upload Limit:** `MAX_CLIENT_SIZE_MB = 25` in `UploadSection.tsx` is decoupled from backend `Settings.max_upload_size_mb`.
4. **MIME Parameter Handling:** Selecting a PDF whose browser-reported type includes parameters (e.g., `application/pdf; charset=utf-8`) passes frontend `.pdf` extension checks (`UploadSection.tsx:36`) but fails backend exact MIME check (`pdf_processor.py:45-48`).
5. **Missing Durable Identifiers & OCR Metadata:** `DocumentProcessResponse` has no `document_id`, `project_id`, `is_scanned`, or `ocr_applied` fields, preventing downstream reference, PDF re-fetching, or scanned-page warnings in the UI.

---

## C. Required API Contracts (Additive — Preserving Existing `/health` & `/documents/process`)

Keep `/api/v1/health` and `/api/v1/documents/process` intact for backward compatibility, and introduce resource-oriented endpoints under `/api/v1`:

### 1. Projects & Configuration
- `GET /api/v1/config` → `{ max_upload_size_mb, supported_extensions, enabled_rule_packs }` (eliminates hardcoded frontend limits).
- `POST /api/v1/projects` → `{ name, nh_number, state, corridor_length_km, project_mode, consultant_name }` → returns `ProjectSummary` (`project_id`, `status`, `created_at`).
- `GET /api/v1/projects` / `GET /api/v1/projects/{project_id}` → project list & aggregate appraisal summary.

### 2. Multi-Volume Document Upload, Processing Status & PDF Streaming
- `POST /api/v1/projects/{project_id}/documents` (`multipart/form-data`: `file`, `volume_type: "main_report" | "boq" | "schedule" | "drawing" | "annexure"`)
  - Returns `202 Accepted`: `{ document_id, job_id, document_name, volume_type, status: "queued" }`.
- `GET /api/v1/jobs/{job_id}` (or SSE `/api/v1/jobs/{job_id}/events`)
  - Returns: `{ job_id, document_id, stage: "validating" | "extracting_text" | "running_ocr" | "extracting_tables" | "extracting_entities" | "validating_rules" | "completed" | "failed", progress_pct, pages_processed, total_pages, error_detail }`.
- `GET /api/v1/projects/{project_id}/documents` → list of uploaded documents with `page_count`, `scanned_pages_count`, `table_count`, `status`.
- `GET /api/v1/documents/{document_id}/file` → streams original PDF (`Accept-Ranges: bytes`, `application/pdf`) for embedded `pdfjs-dist` viewer.
- `GET /api/v1/documents/{document_id}/pages` → paginated page text, `is_scanned`, `ocr_applied`, and extracted tables.

### 3. Extraction, Validation & Evidence
- `GET /api/v1/projects/{project_id}/extraction` → structured `ExtractionResult`:
  - `project_overview`, `chainages`, `road_geometry`, `pavement_design`, `structures`, `traffic`, `boq_items[]`, each value accompanied by `confidence` and `evidence: EvidenceRef[]`.
- `POST /api/v1/projects/{project_id}/validate` → triggers/re-runs cross-document & IRC/MoRTH rules → `{ job_id }`.
- `GET /api/v1/projects/{project_id}/findings?severity=&category=&status=` → `{ summary: { total, critical, high, medium, low, compliance_score }, findings: ValidationFinding[] }`.
  - Each `ValidationFinding`: `{ finding_id, rule_code, title, category, severity, observation, expected_value, actual_value, review_status, evidence: EvidenceRef[] }`.
  - Each `EvidenceRef`: `{ evidence_id, document_id, document_name, page_number, region_type: "text" | "table" | "drawing", table_id?, row_index?, bbox?: [number, number, number, number], snippet }`.

### 4. Review Actions & Reports
- `PATCH /api/v1/findings/{finding_id}/review` → `{ action: "confirm" | "dismiss" | "resolve" | "flag_for_consultant", remark, reviewer_name }` → returns updated `ValidationFinding` + `audit_trail[]`.
- `POST /api/v1/projects/{project_id}/decision` → `{ decision: "approved" | "conditionally_approved" | "returned_for_revision", remarks }`.
- `GET /api/v1/projects/{project_id}/reports?format=json|pdf|docx|xlsx` → downloads structured appraisal report or BOQ audit sheet.

---

## D. Missing UI Workflows

1. **DPR Project Management Flow:** Create/select a DPR project before uploading volumes so multiple PDFs (Main Report, BOQ, Schedules, Drawings) are grouped under one appraisal.
2. **Two-Phase Upload & Pipeline Progress Flow:** Show upload transfer percentage followed by per-stage backend job polling (`OCR`, `Tables`, `Entities`, `Validation`) instead of a single blocking spinner.
3. **Structured Extraction Explorer:** Domain tabs (Overview, Pavement, Structures, BOQ Table, Schedules) with search/filter and clickable citation badges.
4. **Validation Findings Workbench:** Replace [ValidationPlaceholder.tsx](frontend/src/components/ValidationPlaceholder.tsx) with severity summary cards, category/severity filters, and finding detail drawer.
5. **Split-Pane Evidence & PDF Viewer:** Clicking any finding or extracted value opens the source PDF via `GET /documents/{id}/file` at the exact `page_number` and highlights `bbox` / table row.
6. **Cross-Document Comparison View:** Side-by-side reconciliation of mismatched numbers across DPR volumes (e.g., Executive Summary length/cost vs. BOQ total vs. Schedule A).
7. **Review, Sign-Off & Report Export Flow:** Action buttons + remark modal per finding, overall project appraisal decision, and report download buttons.

---

## E. Integration Dependencies

```text
[Env & 413 Fix + Streaming Upload]
        │
        ▼
[Persistence (DB + File Store) + Project/Document IDs] ──► [PDF File Streaming Endpoint]
        │                                                            │
        ├──► [OCR + pdfplumber Table/BBox Extraction] ──► [Async Job Status API]
        │            │
        │            ▼
        │    [Entity Extraction + EvidenceRef] ──► [Frontend Extraction & Evidence UI]
        │            │
        │            ▼
        └──► [Validation Engine (BOQ, Cross-Doc, IRC)] ──► [Frontend Findings & Review UI]
                     │
                     ▼
             [Report Exporter] ──► [Frontend Report Download UI]
```

Key architectural rules:
- **No unnecessary rewrites:** Keep `health.py`, `config.py`, `documents.py` (after fixing 413 + streaming + threadpool), `pdf_processor.py` (extend rather than replace), and frontend `Sidebar.tsx` / `UploadSection.tsx` / `ProcessingStatus.tsx` (wrap into routed views and fix targeted bugs).
- **Frontend depends on Backend durable IDs & PDF streaming:** Embedded evidence highlighting cannot work until the backend persists uploaded PDFs with `document_id` and serves `GET /documents/{document_id}/file`.
- **Async before heavy AI/OCR:** Multi-hundred-page DPR OCR and LLM extraction will exceed browser HTTP timeouts unless moved behind `202 Accepted` + job polling.

---

## F. Recommended Implementation Order

### Phase 1 — Stabilize Foundation (Preserve Existing Code)
1. **Backend:** Provision `.venv` from [requirements.txt](backend/requirements.txt), fix `HTTP_413_CONTENT_TOO_LARGE` in [documents.py](backend/app/api/routes/documents.py#L38), add streaming size check + threadpool offload, and normalize MIME parameters in [pdf_processor.py](backend/app/document_processing/pdf_processor.py). Verify `pytest` passes 7/7.
2. **Frontend:** Run `npm install`, verify `npm run build`, fix `detail` array error parsing in [api.ts](frontend/src/services/api.ts), lock dropzone during upload, reset `<input type="file">`, fix stale `lastResult` banner in [UploadSection.tsx](frontend/src/components/UploadSection.tsx), and add responsive sidebar drawer + **DPR SENTRY** branding.

### Phase 2 — Persistence, Multi-Document Ingestion & PDF Streaming
3. **Backend:** Add SQLite/PostgreSQL schema (`Project`, `Document`, `Page`, `ExtractedTable`, `Job`) + file storage, `POST /projects`, `POST /projects/{id}/documents` (async `job_id`), `GET /jobs/{job_id}`, and `GET /documents/{id}/file`. Upgrade `pdf_processor.py` with scanned-page detection, OCR, and `pdfplumber` tables with `bbox`.
4. **Frontend:** Add `react-router-dom` and `@tanstack/react-query`, build Project List/Create screen, multi-volume uploader with job-status polling, and integrate `pdfjs-dist` viewer.

### Phase 3 — Extraction, Validation & Evidence Linking
5. **Backend:** Implement `app/extraction/` (structured DPR fields + BOQ items + `EvidenceRef`), `app/validation/` (completeness, BOQ arithmetic, cross-document mismatches, IRC/MoRTH rules), and `app/evidence/` (findings API with severity & citations).
6. **Frontend:** Build Extraction Explorer, replace `ValidationPlaceholder.tsx` with the Findings Workbench, and wire click-to-highlight in the split-pane PDF Evidence Inspector.

### Phase 4 — Review Workflow, Reporting & Hardening
7. **Backend:** Implement `PATCH /findings/{id}/review`, `POST /projects/{id}/decision`, and `app/reports/` (JSON/PDF/DOCX/XLSX exports).
8. **Frontend:** Add reviewer action controls, appraisal sign-off, cross-document comparison matrix, and report export buttons; add pagination/virtualization to `ProcessingStatus` and automated tests on both stacks.
