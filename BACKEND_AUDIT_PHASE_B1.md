# DPR SENTRY — PHASE B1: COMPLETE BACKEND AUDIT REPORT

**Project:** DPR SENTRY (AI-Powered DPR Intelligence & Validation Platform — NHAI Innovation Hackathon 8.0)  
**Audit Scope:** Read-only comprehensive technical audit of `backend/` on **`origin/main` at commit `a6a5689`**  
**Workspace Note:** The currently checked-out local branch (`frontend` at commit `842d2fe`) only contains Stage 2 backend code merged prior to commits `e29029f`, `d5f9564`, `e6f37a3`, and `a6a5689` on `origin/main`. To keep the working tree strictly unmodified, this audit inspected a read-only detached worktree of `origin/main` (`a6a5689`).  
**Audit Date:** 2026-12-04  

---

## 1. Executive summary

The latest backend on `origin/main` (`a6a5689`) has progressed substantially beyond the earlier Stage 2 baseline. It implements a modular FastAPI + SQLAlchemy 2.0 backend with **43 registered API endpoints**, **9 persisted relational tables** managed via **4 Alembic migrations**, streaming PDF upload hardening, PyMuPDF/pdfplumber text and table extraction, a `TesseractOcrEngine` wrapper (with mixed-page image-region support), deterministic regex/table entity extraction across 8 highway domains, conservative cross-document/consistency validation with a strict `VERIFIED` standards gate and confidence-downgrade policy, an evidence-backed review observation state machine, and PDF/DOCX/Excel report generators.

However, **the backend is not production-ready or Render-deployment-ready in its current state**:
- **Application Boot & Test Execution Blocked in Host Environment:** Importing `app.main` crashes immediately with `ModuleNotFoundError: No module named 'openpyxl'` because `app/reports/report_service.py` eagerly imports all three report renderers at startup. On the host Python 3.12.10 environment, `openpyxl`, `reportlab`, and `psycopg` are absent, and 8 installed packages (`fastapi`, `uvicorn`, `python-multipart`, `pydantic-settings`, `sqlalchemy`, `alembic`, `python-docx`, `httpx`) fail `backend/requirements.txt` minimum version constraints. Only 9 of 25 test files could be collected (`27 passed, 1 skipped`); 16 test files errored during collection.
- **Unverified External Runtime Dependencies (OCR & PostgreSQL):** The `tesseract` system binary is not installed (`OcrAvailability.available=False`), and no PostgreSQL instance or `TEST_POSTGRES_URL` is available. Live OCR on image-only PDFs and live PostgreSQL CRUD/migration execution remain **unverified**.
- **No Authentication, No Background Jobs, No CI/CD, No Deployment Config:** 41 of 43 routes have zero authentication/authorization; document ingestion/extraction/validation/reporting run synchronously inside HTTP request handlers with no persistent job queue; `.github/workflows/` does not exist; and no `render.yaml`, `Dockerfile`, or `Procfile` exists.
- **Frontend–Backend Contract Gaps:** The current `frontend/` expects `/api/v1/config`, `/api/v1/jobs/{job_id}`, `/api/v1/documents/{document_id}/file` (PDF binary stream), `POST /api/v1/projects/{project_id}/documents` (direct project upload), project-level extraction/findings/reports routes, and structured NHAI project fields (`state`, `corridor_length_km`, `project_mode`, `consultant_name`), none of which exist in `origin/main` (`a6a5689`).

**Overall Backend Readiness Score:** **58 / 100** (see Section 16 for exact scoring breakdown).

---

## 2. Current backend architecture

### 2.1 Git History Inspected (`origin/main`)
| Commit | Summary | Verified Implementation Status |
|---|---|---|
| `cbc7de0` | Stages 2–6: persistence, P0 hardening, extraction, validation, observations, reporting | Implemented in `app/` modules and routes |
| `b8d9e16` | Merge PR #1 (`frontend`) | Merged `842d2fe` |
| `e29029f` | Backend OCR pipeline, OCR tests, baseline reconciliation docs | `app/document_processing/ocr_engine.py` + `tests/test_ocr.py` |
| `d5f9564` | P0–P1, Phase B–D extraction, projects, standards register, confidence validation | `projects.py`, `standards.py`, `layout_analyzer.py`, `confidence_policy.py` |
| `e6f37a3` | PostgreSQL compatibility, Alembic migrations & DB safety audit | `alembic/`, `app/core/migrations.py`, Phase E tests |
| `a6a5689` | SQLite FK PRAGMA restoration on migration failure + Phase E closure report | `try...finally:` in `alembic/env.py`, `backend/docs/phase-e-final-closure-report.md` |

### 2.2 Folder Structure & Layering (`backend/`)
- `app/main.py`: FastAPI `create_app()` with `lifespan` startup DB check, CORSMiddleware, and 8 router mounts under `/api/v1`.
- `app/core/`: `config.py` (`Settings` via `pydantic-settings`, anchored to `BACKEND_ROOT/.env`), `database.py` (engine, SQLite PRAGMA listener, `SessionLocal`, `init_db`, `bootstrap_fresh_dev_db_if_empty`), `migrations.py` (schema inspection & legacy SQLite baseline stamping).
- `app/api/routes/`: 8 FastAPI routers (`health.py`, `documents.py`, `projects.py`, `extraction.py`, `validation.py`, `observations.py`, `reports.py`, `standards.py`).
- `app/models/`: 8 ORM modules defining 9 tables (`ProjectRecord`, `DocumentRecord`, `DocumentPageRecord`, `DocumentTableRecord`, `ExtractedEntityRecord`, `StandardSourceRecord`, `ValidationResultRecord`, `ReviewObservationRecord`, `ObservationEvidenceRecord`).
- `app/schemas/`: 9 Pydantic DTO modules (`document.py`, `page.py`, `table.py`, `project.py`, `extraction.py`, `validation.py`, `observation.py`, `report.py`, `standards.py`).
- `app/services/`: `storage_service.py`, `document_service.py`, `project_service.py`, `extraction_service.py`, `standards_service.py`. (Validation, observation, and report services live inside their own domain packages `app/validation/validation_service.py`, `app/observations/observation_service.py`, `app/reports/report_service.py`.)
- `app/document_processing/`: `pdf_processor.py`, `ocr_engine.py`, `table_extractor.py`, `layout_analyzer.py`.
- `app/extraction/`: `normalizers.py`, `text_extractor.py`, `table_extractor.py`.
- `app/validation/`: `base.py`, `registry.py`, `comparison.py`, `confidence_policy.py`, `domain_readiness.py`, `validation_service.py`, and 7 rule files (`boq_rules.py`, `chainage_rules.py`, `cost_rules.py`, `geometry_rules.py`, `pavement_rules.py`, `requirement_rules.py`, `structure_rules.py`).
- `app/observations/`: `base.py`, `observation_factory.py`, `evidence_builder.py`, `severity_classifier.py`, `templates.py`, `observation_service.py`.
- `app/reports/`: `assembler.py`, `pdf_renderer.py`, `docx_renderer.py`, `excel_renderer.py`, `report_service.py`.
- `app/evidence/`: **Obsolete placeholder** (`__init__.py` containing only `"""Evidence citation and page-reference linking (future phase)."""`).
- `alembic/`: `env.py` + `versions/` (`0001` through `0004`).
- `tests/`: 25 test modules (`test_api.py` through `test_standards_registry.py`).

### 2.3 Incomplete Modules, Duplicates, Unused Code & Inconsistencies
- **Obsolete Placeholder Module:** `backend/app/evidence/__init__.py` remains a 1-line placeholder even though evidence building is implemented in `app/observations/evidence_builder.py`.
- **Stray Debug Artifacts Committed in `backend/`:** `backend/uvicorn_test.py` (creates a trivial hello-world FastAPI app), `backend/uvicorn-test.log`, and `backend/uvicorn-test-error.log` are tracked in `origin/main`.
- **Unused Imports:**
  - `backend/app/main.py:17`: `init_db` is imported from `app.core.database` but never called (`bootstrap_fresh_dev_db_if_empty()` is called instead).
  - `backend/app/api/routes/documents.py:3`: `import os` is unused.
- **Inconsistent Service Placement:** 5 services reside under `app/services/`, while `validation_service.py`, `observation_service.py`, and `report_service.py` live in `app/validation/`, `app/observations/`, and `app/reports/`.
- **Stale Documentation:** Root `README.md` still identifies `"Current Stage: Stage 2"`, omits Alembic/PostgreSQL/OCR/Stages 3–6, and tells developers to create a Python 3.11 `uv` venv.
- **No Circular Imports Found:** `python -B -m compileall -q app tests` exited `0`, and module imports follow clean downward dependency (`api -> services -> domain/models/core`), except for the eager renderer dependency bug detailed in Section 13.

---

## 3. Implemented API endpoints

All routes below are mounted in `backend/app/main.py` under `settings.api_v1_prefix` (`/api/v1`), totaling **43 registered endpoints**.

> **OpenAPI Verification Status:** **BLOCKED IN HOST ENVIRONMENT.** Running `python -B -c "from app.main import app; schema = app.openapi()"` failed at `app/main.py:13 -> app/api/routes/reports.py:8 -> app/reports/report_service.py:9 -> app/reports/excel_renderer.py:4` with `ModuleNotFoundError: No module named 'openpyxl'`. Route table below is verified from direct inspection of `app/api/routes/*.py`.

### 3.1 Health (`app/api/routes/health.py`)
| Method | Path | Purpose | Request Schema | Response Schema | Auth | DB Dep | Errors | Status |
|---|---|---|---|---|---|---|---|---|
| `GET` | `/api/v1/health` | Liveness + DB connectivity (`SELECT 1`) | Query/None | `HealthResponse` (`200`) / JSON (`503`) | None | `get_db` | `503` (DB unreachable, sanitized msg) | Implemented |

### 3.2 Documents (`app/api/routes/documents.py`)
| Method | Path | Purpose | Request Schema | Response Schema | Auth | DB Dep | Errors | Status |
|---|---|---|---|---|---|---|---|---|
| `POST` | `/api/v1/documents` | Stream PDF upload, optional OCR, extract pages/tables, persist | Multipart `file`, Form `document_type` | `DocumentUploadResponse` (`201`) | None | `get_db` | `400`, `413`, `422`, `500` | Implemented |
| `POST` | `/api/v1/documents/process` | Stage 1 stateless-compat extraction (still persists via same pipeline) | Multipart `file` | `DocumentProcessResponse` (`200`) | None | `get_db` | `400`, `413`, `422`, `500` | Implemented |
| `GET` | `/api/v1/documents` | Paginated, filtered, sorted document list | Query `page`, `page_size`, `search`, `document_type`, `status`, `sort_by`, `sort_order` | `DocumentListResponse` (`200`) | None | `get_db` | `422` | Implemented |
| `GET` | `/api/v1/documents/{document_id}` | Retrieve document metadata + extraction summary | Path `document_id` (UUID) | `DocumentDetailResponse` (`200`) | None | `get_db` | `400`, `404` | Implemented |
| `GET` | `/api/v1/documents/{document_id}/status` | Document processing counts & summary | Path `document_id` | `DocumentStatusResponse` (`200`) | None | `get_db` | `400`, `404` | Implemented |
| `GET` | `/api/v1/documents/{document_id}/pages` | Paginated extracted page texts | Path + Query `page`, `page_size` | `PageListResponse` (`200`) | None | `get_db` | `400`, `404`, `422` | Implemented |
| `GET` | `/api/v1/documents/{document_id}/pages/{page_number}` | Single page full extracted text | Path `document_id`, `page_number` (>=1) | `PageDetailResponse` (`200`) | None | `get_db` | `400`, `404`, `422` | Implemented |
| `GET` | `/api/v1/documents/{document_id}/tables` | Persisted extracted PDF tables | Path + Query `page_number` | `TableListResponse` (`200`) | None | `get_db` | `400`, `404`, `422` | Implemented |
| `DELETE` | `/api/v1/documents/{document_id}` | Delete stored PDF file and cascade DB rows | Path `document_id` | `DocumentDeleteResponse` (`200`) | None | `get_db` | `400`, `404`, `500` | Implemented |

### 3.3 Projects (`app/api/routes/projects.py`)
| Method | Path | Purpose | Request Schema | Response Schema | Auth | DB Dep | Errors | Status |
|---|---|---|---|---|---|---|---|---|
| `POST` | `/api/v1/projects` | Create project record | `ProjectCreate` | `ProjectResponse` (`201`) | None | `get_db` | `422`, `500` | Implemented |
| `GET` | `/api/v1/projects` | Paginated project list with optional search | Query `page`, `page_size`, `search` | `ProjectListResponse` (`200`) | None | `get_db` | `422` | Implemented |
| `GET` | `/api/v1/projects/{project_id}` | Retrieve project detail + document count | Path `project_id` | `ProjectResponse` (`200`) | None | `get_db` | `400`, `404` | Implemented |
| `PATCH` | `/api/v1/projects/{project_id}` | Partial metadata update | Path + `ProjectUpdate` | `ProjectResponse` (`200`) | None | `get_db` | `400`, `404`, `422`, `500` | Implemented |
| `DELETE` | `/api/v1/projects/{project_id}` | Delete project, setting `documents.project_id=NULL` | Path `project_id` | `ProjectDeleteResponse` (`200`) | None | `get_db` | `400`, `404`, `500` | Implemented |
| `GET` | `/api/v1/projects/{project_id}/documents` | List documents assigned to project | Path `project_id` | `ProjectDocumentsListResponse` (`200`) | None | `get_db` | `400`, `404` | Implemented |
| `POST` | `/api/v1/projects/{project_id}/documents/{document_id}` | Associate existing document with project (`409` if owned elsewhere) | Path `project_id`, `document_id` | `ProjectDocumentAssociationResponse` (`200`) | None | `get_db` | `400`, `404`, `409`, `500` | Implemented |
| `DELETE` | `/api/v1/projects/{project_id}/documents/{document_id}` | Unassign document from project without deleting doc | Path `project_id`, `document_id` | `ProjectDocumentAssociationResponse` (`200`) | None | `get_db` | `400`, `404`, `500` | Implemented |
| `POST` | `/api/v1/projects/{project_id}/validate` | Cross-doc validation persisted on `primary_document_id` | Path + optional `ProjectValidationRequest` | `ValidationRunResponse` (`200`) | None | `get_db` | `400`, `404`, `500` | Implemented (Partial scope) |

### 3.4 Engineering Extraction (`app/api/routes/extraction.py`)
| Method | Path | Purpose | Request Schema | Response Schema | Auth | DB Dep | Errors | Status |
|---|---|---|---|---|---|---|---|---|
| `POST` | `/api/v1/documents/{document_id}/extract` | Run deterministic entity extraction & replace doc entities | Path `document_id` | `ExtractionRunResponse` (`200`) | None | `get_db` | `400`, `404`, `500` | Implemented |
| `GET` | `/api/v1/documents/{document_id}/extraction` | Query persisted entities with filters & pagination | Path + Query filters (`entity_type`, `field_name`, `extraction_status`, `page_number`, `search`) | `ExtractionListResponse` (`200`) | None | `get_db` | `400`, `404`, `422` | Implemented |
| `GET` | `/api/v1/documents/{document_id}/extraction/summary` | Aggregate counts by entity type/status + OCR gap count | Path `document_id` | `ExtractionSummaryResponse` (`200`) | None | `get_db` | `400`, `404` | Implemented |
| `GET` | `/api/v1/documents/{document_id}/extraction/{entity_id}` | Single extracted entity detail | Path `document_id`, `entity_id` | `ExtractedEntityResponse` (`200`) | None | `get_db` | `400`, `404` | Implemented |

### 3.5 Validation (`app/api/routes/validation.py`)
| Method | Path | Purpose | Request Schema | Response Schema | Auth | DB Dep | Errors | Status |
|---|---|---|---|---|---|---|---|---|
| `POST` | `/api/v1/documents/{document_id}/validate` | Run validation rules across doc (+ optional related docs) & persist | Path + optional `ValidationRunRequest` | `ValidationRunResponse` (`200`) | None | `get_db` | `400`, `404`, `500` | Implemented |
| `GET` | `/api/v1/documents/{document_id}/validations` | Paginated validation findings with category/status/rule filters | Path + Query filters | `ValidationListResponse` (`200`) | None | `get_db` | `400`, `404`, `422` | Implemented |
| `GET` | `/api/v1/documents/{document_id}/validations/summary` | Counts by status/category + domain readiness summary | Path `document_id` | `ValidationSummaryResponse` (`200`) | None | `get_db` | `400`, `404` | Implemented |
| `GET` | `/api/v1/documents/{document_id}/validations/{validation_id}` | Retrieve single persisted validation result | Path `document_id`, `validation_id` | `ValidationResultResponse` (`200`) | None | `get_db` | `400`, `404` | Implemented |

### 3.6 Observations & Review (`app/api/routes/observations.py`)
| Method | Path | Purpose | Request Schema | Response Schema | Auth | DB Dep | Errors | Status |
|---|---|---|---|---|---|---|---|---|
| `POST` | `/api/v1/documents/{document_id}/observations/generate` | Generate observations & evidences for `FAIL`/`REVIEW_REQUIRED`, preserving reviewed items | Path `document_id` | `ObservationGenerateResponse` (`200`) | None | `get_db` | `400`, `404`, `500` | Implemented |
| `GET` | `/api/v1/documents/{document_id}/observations` | Paginated observations filtered by severity, status, category | Path + Query filters | `ObservationListResponse` (`200`) | None | `get_db` | `400`, `404`, `422` | Implemented |
| `GET` | `/api/v1/documents/{document_id}/observations/summary` | Counts by severity, status, category | Path `document_id` | `ObservationSummaryResponse` (`200`) | None | `get_db` | `400`, `404` | Implemented |
| `GET` | `/api/v1/documents/{document_id}/observations/{observation_id}` | Detailed observation with evidence list | Path `document_id`, `observation_id` | `ObservationDetailResponse` (`200`) | None | `get_db` | `400`, `404` | Implemented |
| `GET` | `/api/v1/documents/{document_id}/observations/{observation_id}/evidence` | List source evidence rows attached to an observation | Path `document_id`, `observation_id` | `list[ObservationEvidenceResponse]` (`200`) | None | `get_db` | `400`, `404` | Implemented |
| `PATCH` | `/api/v1/documents/{document_id}/observations/{observation_id}/review` | Transition observation review status (`ACCEPTED`, `REJECTED`, `NEEDS_CLARIFICATION`, `RESOLVED`) | Path + `ObservationReviewRequest` | `ObservationDetailResponse` (`200`) | None | `get_db` | `400`, `404`, `422`, `500` | Implemented |

### 3.7 Reports (`app/api/routes/reports.py`)
| Method | Path | Purpose | Request Schema | Response Schema | Auth | DB Dep | Errors | Status |
|---|---|---|---|---|---|---|---|---|
| `GET` | `/api/v1/documents/{document_id}/reports/pdf` | Generate & download PDF triage report | Path + Query filters (`severity`, `observation_status`, `observation_category`) | Binary `application/pdf` (`200`) | None | `get_db` | `400`, `404`, `422`, `500` | Implemented (Blocked by missing `reportlab`/`openpyxl` locally) |
| `GET` | `/api/v1/documents/{document_id}/reports/docx` | Generate & download Word `.docx` report | Path + Query filters | Binary `application/vnd...wordprocessingml.document` (`200`) | None | `get_db` | `400`, `404`, `422`, `500` | Implemented (Blocked locally) |
| `GET` | `/api/v1/documents/{document_id}/reports/excel` | Generate & download 4-sheet `.xlsx` observation register | Path + Query filters | Binary `application/vnd...spreadsheetml.sheet` (`200`) | None | `get_db` | `400`, `404`, `422`, `500` | Implemented (Blocked locally) |

### 3.8 Standards Register (`app/api/routes/standards.py`)
| Method | Path | Purpose | Request Schema | Response Schema | Auth | DB Dep | Errors | Status |
|---|---|---|---|---|---|---|---|---|
| `POST` | `/api/v1/standards` | Register standard source (always starts `SOURCE_UNVERIFIED`) | `StandardSourceCreate` | `StandardSourceResponse` (`201`) | None | `get_db` | `409`, `422`, `500` | Implemented |
| `GET` | `/api/v1/standards` | Filtered, paginated list of standard sources | Query `authority`, `document_code`, `edition`, `verification_status`, `publication_year` | `StandardSourceListResponse` (`200`) | None | `get_db` | `422` | Implemented |
| `GET` | `/api/v1/standards/readiness` | 6-domain engineering readiness matrix | Query `document_id` (optional) | JSON summary + domain list (`200`) | None | `get_db` | `400`, `404` | Implemented |
| `GET` | `/api/v1/standards/{source_id}` | Single standard source detail | Path `source_id` | `StandardSourceResponse` (`200`) | None | `get_db` | `400`, `404` | Implemented |
| `PATCH` | `/api/v1/standards/{source_id}` | Update standard source (substantive edits reset status to `SOURCE_UNVERIFIED`) | Path + `StandardSourceUpdate` | `StandardSourceResponse` (`200`) | None | `get_db` | `400`, `404`, `409`, `422`, `500` | Implemented |
| `POST` | `/api/v1/standards/{source_id}/verify` | Promote source to `VERIFIED` or `PARTIAL` | Path + `StandardSourceVerifyRequest` | `StandardSourceResponse` (`200`) | Optional Admin Header (`STANDARDS_ADMIN_VERIFICATION_ENABLED` + `STANDARDS_ADMIN_TOKEN`; `403` when disabled) | `get_db` | `400`, `401`, `403`, `404`, `409`, `500` | Implemented |
| `POST` | `/api/v1/standards/{source_id}/deprecate` | Deprecate source preserving history | Path + `StandardSourceDeprecateRequest` | `StandardSourceResponse` (`200`) | Optional Admin Header (same gate) | `get_db` | `400`, `401`, `403`, `404`, `409`, `500` | Implemented |

### 3.9 Expected/Needed Endpoints NOT Implemented
- `GET /api/v1/config` (runtime limits & feature flags)
- `GET /api/v1/documents/{document_id}/file` (raw PDF binary stream)
- `GET /api/v1/jobs/{job_id}` (or any background jobs table/status API)
- `POST /api/v1/projects/{project_id}/documents` (single-step upload directly into project)
- `GET /api/v1/projects/{project_id}/extraction`, `.../findings`, `.../observations`, `.../reports/{format}` (project-wide queries/exports)

---

## 4. Database and persistence

### 4.1 Engine, ORM & Migrations
- **ORM:** SQLAlchemy 2.0 (`Mapped` / `mapped_column` declarative `Base` in `app/core/database.py`).
- **Default Database:** SQLite (`sqlite:///./data/dpr_intelligence.db` in `app/core/config.py`), configurable to PostgreSQL via `DATABASE_URL` (`normalize_database_url` rewrites `postgres://` and `postgresql://` to `postgresql+psycopg://`).
- **Alembic Migrations (`backend/alembic/`):** 4 sequential revisions verified cleanly by `tests/test_phase_e_migrations.py` on SQLite:
  - `0001_stage1_5_core_schema`: `documents`, `document_pages`, `document_tables`, `extracted_entities`, `validation_results`, `review_observations`, `observation_evidences`.
  - `0002_phase_b_projects`: `projects` + `documents.project_id` FK (`ON DELETE SET NULL`).
  - `0003_phase_c_standards_and_validation_project`: `standards_sources` + `validation_results.project_id` FK (`ON DELETE SET NULL`).
  - `0004_phase_d_layout_metadata`: `document_pages.layout_metadata` (`JSON`).
- **SQLite Migration Safeguard (`alembic/env.py:74-100`):** Disables `PRAGMA foreign_keys=OFF` for `batch_alter_table`, checks `PRAGMA foreign_key_check`, and restores `PRAGMA foreign_keys=ON` in `finally:` even when migration errors occur.
- **Dev vs Prod Startup Initialization (`app/main.py:21-26`, `app/core/config.py`):** `bootstrap_fresh_dev_db_if_empty()` runs `Base.metadata.create_all()` only when `not is_production`, `should_auto_init_db` is True, and an un-versioned SQLite DB has zero tables. Production expects manual `alembic upgrade head`.

### 4.2 Persisted Entities, Foreign Keys & Indexes
1. `projects` (`projects`): metadata + `project_metadata` JSON; `documents` & `validation_results` use `ON DELETE SET NULL`.
2. `documents` (`documents`): UUID PK, metadata, status, `extraction_summary` JSON. Deleting a document deletes disk storage first, then cascades DB deletions cleanly across all child tables (`document_pages`, `document_tables`, `extracted_entities`, `validation_results`, `review_observations`, `observation_evidences`).
3. `document_pages`: `(document_id, page_number)` unique constraint & composite index.
4. `document_tables`: `(document_id, page_number, table_index)` unique constraint & composite index.
5. `extracted_entities`: FK `documents.id` (`CASCADE`), optional `source_table_id` FK `document_tables.id` (`SET NULL`).
6. `validation_results`: FK `documents.id` (`CASCADE`), optional `project_id` FK `projects.id` (`SET NULL`).
7. `review_observations` & `observation_evidences`: FK `documents.id` (`CASCADE`), FK `validation_results.id` (`SET NULL`/`CASCADE`), FK `review_observations.id` (`CASCADE`).
8. `standards_sources`: Unique index on `source_code`, indexes on `authority`, `document_code`, `(document_code, edition)`, `publication_year`, `verification_status`.

### 4.3 Persistence Verification & Risks
- **Verified in Audit:** `tests/test_database.py` and `tests/test_phase_e_migrations.py` + `tests/test_phase_e_legacy_preservation.py` ran and **passed** on SQLite (`tmp_path` isolated DBs). Projects, documents, pages, tables, entities, validations, observations, and evidence records all persist across sessions/restarts.
- **Jobs Do NOT Persist:** No `jobs` table exists; processing state is purely synchronous per HTTP request.
- **PostgreSQL & Concurrency Risks:**
  - `test_phase_e_postgres_integration.py` was **skipped** (no `TEST_POSTGRES_URL`, no `psycopg` installed). Live PostgreSQL DDL/CRUD/pooling behavior is unverified.
  - SQLite (`journal_mode=WAL`, `busy_timeout=5000`) is a single-writer local file DB; under concurrent multi-worker uploads/validations on Render or multi-process Uvicorn/Gunicorn workers, SQLite risks write contention (`database is locked`) and loses all state upon ephemeral disk wipe.

---

## 5. PDF processing and OCR

### 5.1 Upload Validation & Ingestion (`app/api/routes/documents.py`, `app/document_processing/pdf_processor.py`, `app/services/document_service.py`)
- **Streaming Cap & Temp File Safety:** `upload_document` and `process_document` stream request chunks (`64 KB`) to `TEMP_UPLOAD_DIR` (`.tmp_uploads`) via `stream_upload_to_temp_file`, checking `%PDF-` magic bytes within the first `64 bytes` and aborting immediately with HTTP `413` if `file_size > MAX_UPLOAD_SIZE_MB * 1024 * 1024` (default 25 MB). Temporary files are unlinked in `finally:`.
- **Filename & MIME Validation (`validate_filename_and_mime`):** Rejects missing filenames, null bytes, `.` / `..`, non-`.pdf` extensions, and parameterized MIME types outside `{ "application/pdf", "application/x-pdf", "application/octet-stream", "" }` — **weakness:** missing MIME and `application/octet-stream` are permitted.
- **Encrypted & Malformed PDFs (`_validate_pdf_file_structure`):** Uses `mmap` + `pymupdf.open(stream=mv, filetype="pdf")` before persisting permanent storage; rejects `doc.needs_pass` (`400`) and `doc.page_count == 0` (`400`), and catches corrupt PDFs (`422`), ensuring orphaned files are never left in `UPLOAD_STORAGE_DIR` (`data/uploads`).

### 5.2 Native Text, Layout Analysis, Table Extraction & OCR
- **Native Text & Layout (`extract_pages_from_path`, `layout_analyzer.py`):** Iterates 1-based pages, detects 2-column reading order, isolates repeated headers/footers while protecting engineering keywords (`filter_repeated_headers_footers`), flags `is_empty_text`, and marks `needs_ocr=True` when `len(text.strip()) < ocr_min_text_chars` (default `20`) and images exist.
- **Table Extraction (`app/document_processing/table_extractor.py`):** Uses `pdfplumber` with bordered lattice first and conservative borderless text fallback guarded by `_is_plausible_borderless_table` (requires >=2 rows, >=2 non-empty cells/row, max 12 columns, non-trivial line lengths). Per-page table extraction errors are isolated as warnings without discarding page text.
- **OCR Implementation (`app/document_processing/ocr_engine.py`):** `TesseractOcrEngine` renders pages at configured DPI (`200` default) via PyMuPDF, applies PIL grayscale/autocontrast and Tesseract OSD auto-rotation, computes word confidence via `pytesseract.image_to_data`, supports mixed-page `ocr_region` extraction on raster regions covering `>= 5%` of page area, and wraps timeouts (`30s` default) cleanly into `status="failed"`.

### 5.3 Critical OCR Verification Finding
- Calling `TesseractOcrEngine(OcrSettings()).check_availability()` in this environment returned:
  `OcrAvailability(available=False, executable_path=None, installed_languages=[], missing_languages=[], reason='Tesseract OCR executable was not found on PATH or configured path.')`
- In `tests/test_ocr.py`, all runnable tests mock `ocr_page` / `pytesseract`, while `test_real_tesseract_ocr_scanned_rotated_table_and_stage3` is skipped whenever `tesseract` is missing.
- **Conclusion:** OCR orchestration code exists in Python, **but live OCR on an actual image-only PDF could not be verified and does NOT work out-of-the-box without installing the external Tesseract binary and language packs.**

---

## 6. Engineering extraction

### 6.1 Implemented Pipeline (`app/services/extraction_service.py`, `app/extraction/*`)
Extraction is **100% deterministic** (regex + labeled continuations + header-scored table row parsing; zero LLM or ungrounded inference):
- **8 Supported `EntityType` Categories (`app/schemas/extraction.py`):**
  1. `project_metadata`: `project_name`, `nh_number`, `state`, `district`, `package_number`, `project_authority`, `concessionaire`, `road_category`, `design_speed`, `project_length`.
  2. `chainage`: `chainage_range` (`0+000 to 12+500`, `Km 0.0 to Km 12.5`) and `chainage_point` normalized to integer metres (`normalizers.py`).
  3. `road_geometry`: `carriageway_width`, `lane_width`, `shoulder_width`, `median_width`, `formation_width`, `right_of_way`, `road_length`, `number_of_lanes` (supports compound `"2 x 7.0 m"` multiplication via `Decimal`).
  4. `pavement_design`: `GSB`, `WMM`, `WBM`, `DBM`, `BC`, `PQC`, `DLC`, `CTSBM`, `SMA`, `SDBC` thickness normalized to `millimetres` (with explicit `"ambiguous"` status when units are omitted).
  5. `structure`: `Major Bridge`, `Minor Bridge`, `ROB`, `RUB`, `VUP`, `PUP`, `Box/Pipe/Slab Culvert`, `Flyover`, `Underpass` + `span`, `openings`, `length`/`width`/`height`, and optional `chainage_m`.
  6. `boq_schedule`: parsed from table headers (`item no`, `description`, `unit`, `quantity`, `rate`, `amount`) carrying normalized numeric fields in `attributes`.
  7. `cost_estimate`: text extraction covers only 4 component/total headings (`construction_cost`, `land_acquisition_cost`, `utility_shifting_cost`, `grand_total_cost`) plus table cost heads, normalized to `INR_lakh` / `INR_crore` / `INR`.
  8. `traffic_survey`: `aadt`, `traffic_volume_pcu`, `cbr`, `msa`.

### 6.2 Provenance, Confidence & Frontend Compatibility
- **Traceability:** Every `ExtractedEntityRecord` stores `document_id`, `page_number`, `source_table_id`, `source_row_index`, `source_text` (clamped 320 chars), `extraction_method`, deterministic heuristic `confidence` (`0.50`–`0.92`, capped by `ocr_confidence` when OCR-derived), and `extraction_status` (`extracted`, `partial`, `ambiguous`).
- **Missing Engineering Coverage (`validation/domain_readiness.py`):** Horizontal curves, vertical gradients, sight distance, superelevation, pavement material grades, design life, traffic growth rate, VDF, axle-load spectrum, hydrological catchment/discharge/HFL, geotechnical SBC/foundation/scour depth, and SOR schedule references are **not extracted**.
- **Frontend Explorer Gap:** The frontend `ExtractionExplorerPage` (`/projects/:id/extraction`) queries `GET /api/v1/projects/{project_id}/extraction`. The backend **only** provides document-level `GET /api/v1/documents/{document_id}/extraction`, not project-level aggregation.

---

## 7. Validation engine

### 7.1 Execution Model & Safety Controls (`app/validation/*`)
The engine is **purely deterministic** (no LLM). `build_default_registry()` registers **9 active rules** executed inside `RuleRegistry.run_all`:
- **Strict Applicability Gate:** Checks `applicable_document_types` (though rules inspected don't restrict types unexpectedly).
- **Mandatory Standards-Verification Gate (`registry.py:92-141` & `requirement_rules.py:53-103`):** Any rule with `rule_kind == "STANDARDS_COMPLIANCE"` or `source_id` checks `StandardSourceRecord.verification_status == "VERIFIED"`. Missing or `SOURCE_UNVERIFIED` / `PARTIAL` / `DEPRECATED` sources are forced to **`NOT_EVALUATED`** (never `PASS`/`FAIL`). **Zero hardcoded IRC/MoRTH thresholds exist in the codebase.**
- **Confidence Downgrade Policy (`confidence_policy.py`):** Any `FAIL` backed by entities with `extraction_status in {"ambiguous", "partial", "needs_ocr", "error"}` or `confidence < 0.65` (including low-confidence OCR) is automatically downgraded to **`REVIEW_REQUIRED`** unless cross-source `CONSISTENCY` has >= 2 independent reliable entities.
- **Exception Isolation:** Exceptions inside `rule.evaluate()` are trapped and persisted as `validation_status="ERROR"` without aborting other rules.

### 7.2 Implemented Rules Inventory
| Rule ID | Class | Scope / Behavior | Traceability & Verification Status |
|---|---|---|---|
| `VAL-CH-001` | `ChainageRangeConsistencyRule` | Checks `end_m >= start_m` and cross-reference agreement across chainage ranges | Internal consistency only (verified) |
| `VAL-CH-002` | `StructureChainageConsistencyRule` | Compares chainage of matched structures (`group_structures_by_identity`) | Internal consistency only (verified) |
| `VAL-GEO-001` | `RoadGeometryConsistencyRule` | Normalizes & compares geometry params (`carriageway_width`, `lane_width`, `design_speed`, etc.) | Internal consistency only (verified) |
| `VAL-PAV-001` | `PavementThicknessConsistencyRule` | Compares layer thickness per layer across text/tables | Internal consistency only (verified) |
| `VAL-STR-001` | `StructureDimensionConsistencyRule` | Compares `span`, `length`, `width`, `height`, `openings` for identified structures | Internal consistency only (verified) |
| `VAL-BOQ-001` | `BOQConsistencyRule` | Flags missing item fields (`item_number`, `unit`, `quantity`, `rate`) and duplicate item numbers with unit mismatches | Internal completeness/consistency (verified) |
| `VAL-BOQ-002` | `BOQArithmeticRule` | Recomputes `Decimal(quantity) * Decimal(rate)` (`ROUND_HALF_UP` 2dp) vs `amount` | Deterministic arithmetic (verified) |
| `VAL-COST-001` | `CostEstimateConsistencyRule` | Reconciles repeated cost headings and component sum vs grand total in `INR_lakh` | Internal arithmetic/consistency; vulnerable to incomplete prose cost extraction (verified) |
| `VAL-REQ-001` | `ExplicitEngineeringRequirementRule` | Evaluates caller-supplied min/max bounds against `VERIFIED` `standards_sources` or caller-supplied unverified bounds | Traceable only when caller/admin registers & verifies external IRC/MoRTH clauses; returns `NOT_EVALUATED` by default (verified) |

### 7.3 Missing Validation Capabilities
- No pre-seeded official IRC (`IRC:SP:73`, `IRC:SP:84`, `IRC:SP:87`, `IRC:37`, `IRC:58`, `IRC:67`) or MoRTH clause library exists (`standards_sources` starts empty).
- Cross-document validation via `POST /api/v1/projects/{project_id}/validate` passes all project document IDs into `ValidationContext`, **but persists `ValidationResultRecord` rows solely under `primary_document_id`** (deleting and replacing that document's prior results in `validation_service.py:181-185`).

---

## 8. Evidence and reporting

### 8.1 Observations & Evidence Traceability (`app/observations/*`)
- `generate_observations_for_document` turns `FAIL` and `REVIEW_REQUIRED` `ValidationResultRecord` items into `ReviewObservationRecord` rows (`OBS-<rule_id>-<seq>`), creating explicit `ObservationEvidenceRecord` children linked via `build_evidences_for_validation` (`document_id`, `document_name`, `page_number`, `source_table_id`, `source_row_index`, `field_name`, `raw_value`, `normalized_value`, `normalized_unit`, `source_text`, `extraction_method`, `extraction_confidence`, `evidence_role`).
- If `source_references` is empty, `evidence_builder.py:20-38` emits an explicit `evidence_type="missing_evidence"` record rather than fabricating provenance, and `severity_classifier.py` conservatively downgrades `FAIL` to `MINOR`.
- **Human Review State Machine (`observation_service.py:34-50`):** `PENDING_REVIEW -> {ACCEPTED, REJECTED, NEEDS_CLARIFICATION}`, `NEEDS_CLARIFICATION -> {ACCEPTED, REJECTED}`, `ACCEPTED -> {RESOLVED, NEEDS_CLARIFICATION}`, with `REJECTED`/`RESOLVED` terminal. Re-running `generate` preserves non-`PENDING_REVIEW` human decisions (`reviewed_keys`).
- **Triage & Actions (`severity_classifier.py`, `templates.py`):** Assigns `CRITICAL`, `MAJOR`, `MINOR`, `ADVISORY` with explicit `suggested_action` templates and policy notes.

### 8.2 Report Generation (`app/reports/*`)
- Read-only `assemble_report_payload` reads persisted Stage 2–5 records directly from the DB (`DocumentRecord`, `ValidationResultRecord`, `ReviewObservationRecord` with `evidences`), embedding `REPORT_DISCLAIMER` and filter criteria (`severity`, `observation_status`, `observation_category`).
- Three renderers exist:
  1. `pdf_renderer.py` (ReportLab A4 paginated PDF with numbered canvas & XML-escaped paragraphs).
  2. `docx_renderer.py` (`python-docx` editable `.docx` tables & sections).
  3. `excel_renderer.py` (`openpyxl` 4-worksheet `.xlsx` with `sanitize_excel_cell` neutralizing leading `=`, `+`, `-`, `@`, `\t`, `\r` against CSV/Excel formula injection).
- **Gaps & Verification:** All three renderers only operate on a single `document_id` (no project-wide report export), and **runtime execution of all 3 report routes could not be verified locally** because `openpyxl` and `reportlab` are missing in Python 3.12 (`docx` is `0.8.11` vs `>=1.1.2`).

---

## 9. Security and reliability

| Control Area | Implementation Observed | Security / Reliability Verdict |
|---|---|---|
| **Authentication & RBAC** | **None** on 41/43 endpoints (`health`, `documents`, `projects`, `extraction`, `validation`, `observations`, `reports`, `POST/GET/PATCH standards`). Only `/standards/{id}/verify` & `/deprecate` check a static shared header token when `STANDARDS_ADMIN_VERIFICATION_ENABLED=true`. | **CRITICAL GAP** — Any unauthenticated client can upload/delete files, delete projects, mutate human review approvals (`PATCH /review`), and register unverified standards. |
| **CORS (`app/main.py:42-50`)** | Rejects `cors_origins=["*"]` when `APP_ENV=production`; restricts methods to `GET, POST, PATCH, DELETE, OPTIONS`; exposes `Content-Disposition`. | **Adequate**, provided `CORS_ORIGINS` is properly set in production env. |
| **Upload & Path Traversal Security** | Streaming `64 KB` upload limit (`25 MB`), `%PDF-` magic-byte header validation, UUID storage filenames (`<uuid>.pdf`), `resolve_safe_storage_path` relative containment check in `storage_service.py`. | **Good** — prevents arbitrary path writes; MIME check still permits `application/octet-stream` / blank. |
| **Secret & Error Leakage** | `Settings.masked_database_url` masks DB passwords; `/health` `503` returns `"Database connectivity check failed."` without tracebacks; rule exceptions return `type(exc).__name__`. No secrets hardcoded in tracked code (`.env` absent; `.env.example` clean). | **Good** |
| **Excel Formula Injection** | `excel_renderer.py:13-22` (`sanitize_excel_cell`) prepends `'` to values starting with `=`, `+`, `-`, `@`, `\t`, `\r`. | **Good** |
| **Request Timeouts & Async Reliability** | `run_in_threadpool` offloads sync work from event loop, but **all heavy processing (`upload`, `OCR`, `table_extractor`, `extract`, `validate`, `reports`) happens synchronously within a single HTTP request**. No rate limiting, no request timeouts on PyMuPDF/pdfplumber (only Tesseract subprocess has `30s` timeout), and no persistent background job worker. | **HIGH RISK** — Multi-hundred-page NHAI DPR PDFs will trigger gateway timeouts (`504`) and threadpool exhaustion under concurrent requests. |

---

## 10. GitHub Actions and CI

- **Inspected Root Paths:** `Test-Path .github` = **`False`**.
- **Findings:** **Zero GitHub Actions workflow files exist anywhere in `origin/main` (`a6a5689`)** (nor on branch `frontend`).
- **Implication:** There are no automated PR/push CI checks for Python linting, compilation, `pytest`, Alembic migrations, frontend TypeScript/Vite build, or security scanning. Any "red-cross" CI failure observed on GitHub would either come from external Vercel GitHub App integration or historical/deleted runs, not an active `.github/workflows/*.yml` check.

---

## 11. Deployment readiness

Inspected deployment manifests in `origin/main` (`a6a5689`):
- `render.yaml`: **Absent (`False`)**
- `Dockerfile` / `backend/Dockerfile`: **Absent (`False`)**
- `Procfile`: **Absent (`False`)**
- `backend/.env`: **Absent** (`.env.example` exists)

### Render / Cloud Hosting Readiness Checklist
| Requirement | Current State | Verdict |
|---|---|---|
| **Start command / host & port binding** | No `Procfile` or `render.yaml` (`uvicorn app.main:app --host 0.0.0.0 --port $PORT` undocumented for prod; `README.md` still shows Stage 2 local command). | **Not Configured** |
| **Production dependency installation** | `backend/requirements.txt` lists 17 minimum bounds (`py311`/`py312` untagged; no `gunicorn`); local Python 3.12 lacks `openpyxl`, `reportlab`, `psycopg`. | **Unverified locally** |
| **Database connection configuration** | `Settings` handles `postgresql://` -> `postgresql+psycopg://` with `pool_pre_ping`, SSL params preserved, `DB_AUTO_INIT=false` in prod. Live Postgres connection **unverified**. | **Code ready / Runtime unverified** |
| **OCR system dependency (`tesseract`)** | Standard Python buildpacks on Render/Heroku do **NOT** install OS `tesseract-ocr`. Without a `Dockerfile` (`apt-get install tesseract-ocr tesseract-ocr-eng`), `OCR_ENABLED=true` fails/skips OCR silently on deployment. | **Blocker for scanned PDFs** |
| **Storage persistence (`data/uploads` & SQLite)** | Local disk paths (`UPLOAD_STORAGE_DIR=data/uploads`, default SQLite `./data/dpr_intelligence.db`) are **ephemeral** on Render unless backed by a paid Persistent Disk + managed PostgreSQL (or S3/object storage). | **Data-loss risk on redeploy** |
| **Healthcheck** | `GET /api/v1/health` runs `SELECT 1`, returns `200`/`503`. Blocked in environments missing `openpyxl`. | **Ready once deps fixed** |

---

## 12. Test execution results

Executed directly on the `origin/main` (`a6a5689`) backend worktree using the host Python 3.12.10 environment:

1. **Bytecode Compilation Check:**
   - Command: `python -B -m compileall -q app tests`
   - Result: **PASSED** (`exit code 0`).
2. **Tesseract OCR Availability Check:**
   - Command: `python -B -c "from app.document_processing.ocr_engine import TesseractOcrEngine, OcrSettings; print(TesseractOcrEngine(OcrSettings()).check_availability())"`
   - Result: `OcrAvailability(available=False, executable_path=None, installed_languages=[], missing_languages=[], reason='Tesseract OCR executable was not found on PATH or configured path.')`
3. **Dependency Audit vs `backend/requirements.txt`:**
   - Compatible (`6/17`): `pymupdf==1.27.2.3`, `pdfplumber==0.11.9`, `pytesseract==0.3.13`, `Pillow==12.2.0`, `pydantic==2.13.4`, `pytest==9.1.1`.
   - Below Required Minimum (`8/17`): `fastapi==0.104.1` (`>=0.115.0`), `uvicorn==0.24.0` (`>=0.32.0`), `python-multipart==0.0.6` (`>=0.0.12`), `pydantic-settings==2.1.0` (`>=2.6.0`), `sqlalchemy==2.0.23` (`>=2.0.36,<2.1`), `alembic==1.13.0` (`>=1.14.0,<2.0`), `python-docx==0.8.11` (`>=1.1.2`), `httpx==0.25.2` (`>=0.27.0`).
   - Missing Completely (`3/17`): `psycopg[binary]` (`>=3.2.0,<3.3`), `reportlab` (`>=4.2.0`), `openpyxl` (`>=3.1.5`).
4. **Full Pytest Suite Execution (`python -B -m pytest -p no:cacheprovider -v`):**
   - Result: **28 tests collected, 16 collection errors (`ModuleNotFoundError: No module named 'openpyxl'`)**, aborted before running tests.
   - Blocked Test Files (16): `test_api.py`, `test_compliance_engine.py`, `test_documents_stage2.py`, `test_ocr.py`, `test_p0_hardening.py`, `test_phase_c_audit.py`, `test_phase_d_confidence.py`, `test_phase_d_e2e.py`, `test_phase_e_database_config.py`, `test_production_readiness.py`, `test_projects.py`, `test_stage3_extraction.py`, `test_stage4_validation.py`, `test_stage5_observations.py`, `test_stage6_reports.py`, `test_standards_registry.py`.
5. **Isolated Runnable Pytest Subset Execution (9 non-`openpyxl`-importing files):**
   - Command: `python -B -m pytest -p no:cacheprovider -v tests/test_database.py tests/test_extraction.py tests/test_p1_extraction_normalization.py tests/test_phase_d_entities.py tests/test_phase_d_layout.py tests/test_phase_d_tables.py tests/test_phase_e_legacy_preservation.py tests/test_phase_e_migrations.py tests/test_phase_e_postgres_integration.py`
   - Result: **`27 passed, 1 skipped, 0 failed in 8.53s`**.
   - Skipped Test: `tests/test_phase_e_postgres_integration.py` (`TEST_POSTGRES_URL` not configured; no PostgreSQL server available).
6. **Tests Not Implemented:**
   - Real multi-worker concurrency / write-contention load tests.
   - Real external PostgreSQL integration execution in CI.
   - Real Tesseract OCR execution against multi-page scanned/rotated DPR PDFs in CI.
   - End-to-end authentication/authorization tests (no auth exists).

*(Note: `backend/docs/phase-e-final-closure-report.md` records an earlier run inside a separate untracked `.venv` claiming `95 passed, 2 skipped`, with Postgres and real Tesseract skipped; that external `.venv` is not part of the repository or current host environment.)*

---

## 13. Confirmed bugs

### Bug 1 — Eager Report Renderer Imports Crash FastAPI Application Boot When Optional Export Packages Are Missing
- **Severity:** High
- **Exact file and function:** `backend/app/reports/report_service.py` (lines 8–10 module import) imported by `backend/app/api/routes/reports.py` (line 8) imported by `backend/app/main.py` (line 13).
- **Actual observed behavior:** Module-level imports of `render_docx_report`, `render_excel_report`, and `render_pdf_report` execute unconditionally at ASGI import time. If `openpyxl` (or `reportlab` / `python-docx`) is missing, the entire FastAPI server, `/api/v1/health`, `/openapi.json`, and 16 of 25 backend test files crash on import.
- **Expected behavior:** Core application routes (`/health`, `/documents`, `/projects`, `/extraction`, `/validation`, `/observations`, `/standards`) should boot and serve OpenAPI documentation even if an optional export library fails to import, or report renderers should be lazily imported inside `generate_report_bytes()` / explicitly validated at packaging time.
- **Reproduction steps / test evidence:** Run `python -B -c "from app.main import app"` in an environment without `openpyxl` -> fails with `ModuleNotFoundError: No module named 'openpyxl'` at `app/reports/excel_renderer.py:4`.
- **Recommended fix:** Lazy-import `render_pdf_report`, `render_docx_report`, and `render_excel_report` inside `generate_report_bytes()` in `app/reports/report_service.py` (returning HTTP `501`/`503` cleanly if a renderer dependency is absent) AND provision a synchronized `.venv` / Docker build from `requirements.txt`.

### Bug 2 — Cross-Document Project Validation Overwrites Single-Document Validation Results
- **Severity:** Medium
- **Exact file and function:** `backend/app/api/routes/projects.py` (`validate_project_documents_endpoint`, lines 196–244) and `backend/app/validation/validation_service.py` (`run_document_validation`, lines 73–192).
- **Actual observed behavior:** `POST /api/v1/projects/{project_id}/validate` picks `primary_id = req.primary_document_id or project_docs[0].id` and calls `run_document_validation`. That deletes all rows in `validation_results WHERE document_id == doc.id` and saves the cross-project findings solely under `primary_id`. Calling single-doc validation on `project_docs[0]` later wipes project-wide findings, and calling project validation with another `primary_document_id` leaves stale cross-project findings on the previous primary doc.
- **Expected behavior:** Project-level validation runs should either target project scope cleanly (`project_id` run records without clobbering single-document validation history) or maintain an explicit validation-run/scope discriminator.
- **Reproduction steps / test evidence:** Inspected `validation_service.py:181-185`: `delete(ValidationResultRecord).where(ValidationResultRecord.document_id == doc.id)`.
- **Recommended fix:** Separate single-document consistency runs from project-level validation runs (e.g., introduce a `validation_runs` / scope key or query `ValidationResultRecord` by `project_id` with dedicated `GET /api/v1/projects/{project_id}/validations` and observation/report aggregation).

### Bug 3 — MIME Validation Accepts Blank MIME Types and Generic `application/octet-stream`
- **Severity:** Medium
- **Exact file and function:** `backend/app/document_processing/pdf_processor.py` (`validate_filename_and_mime`).
- **Actual observed behavior:** `validate_filename_and_mime` permits empty `content_type` or `application/octet-stream` for uploaded files as long as `.pdf` extension and `%PDF-` magic bytes match.
- **Expected behavior:** Production APIs should enforce strict MIME allowlisting (`application/pdf`, `application/x-pdf`, rejecting ambiguous `application/octet-stream` unless explicitly enabled for legacy clients).
- **Reproduction steps / test evidence:** Code inspection of `pdf_processor.py` `ALLOWED_MIME_TYPES` / `normalize_content_type` logic (parameterized MIME normalized, `application/octet-stream` and `""` allowed).
- **Recommended fix:** Restrict upload MIME types to `{"application/pdf", "application/x-pdf"}` (requiring valid browser/client `Content-Type`) while retaining `%PDF-` + PyMuPDF structural inspection.

### Bug 4 — Narrow Prose Cost Headings in `COST_PATTERNS` Cause Partial Cost Component Extraction
- **Severity:** Medium
- **Exact file and function:** `backend/app/extraction/text_extractor.py` (`COST_PATTERNS`, lines 135–140) and `backend/app/validation/cost_rules.py` (`CostEstimateConsistencyRule.evaluate`).
- **Actual observed behavior:** Prose regexes only recognize 4 component/total headings (`construction_cost`, `land_acquisition_cost`, `utility_shifting_cost`, `grand_total_cost`). Other typical NHAI DPR project cost heads (e.g., environmental mitigation, shifting/relocation outside exact wording, contingencies, supervision, escalation, GST) in prose are ignored, while `VAL-COST-001` compares the sum of extracted `component_cost` rows against `grand_total`.
- **Expected behavior:** Missing prose cost heads should not silently feed an incomplete sum comparison without flagging incomplete component coverage.
- **Reproduction steps / test evidence:** Inspected `text_extractor.py:135-140` (`COST_PATTERNS` has 4 entries) and `cost_rules.py` (`CostEstimateConsistencyRule`).
- **Recommended fix:** Expand `COST_PATTERNS` / table-row cost taxonomy and annotate `VAL-COST-001` total-reconciliation checks so partial prose-only cost sets trigger `REVIEW_REQUIRED` rather than false `FAIL` unless extracted from a structured cost-abstract table.

### Bug 5 — Stray Debug Server Script, Test Logs, Unused Imports, and Obsolete `app/evidence` Package Checked Into Repository
- **Severity:** Low
- **Exact file and function:** `backend/uvicorn_test.py` (lines 1–10), `backend/uvicorn-test.log`, `backend/uvicorn-test-error.log`, `backend/app/evidence/__init__.py` (line 1), `backend/app/main.py` (line 17), `backend/app/api/routes/documents.py` (line 3), `README.md`.
- **Actual observed behavior:** Debug logs and a dummy `uvicorn_test.py` sit in `backend/`, `app/evidence/__init__.py` advertises unimplemented future work despite `app/observations/evidence_builder.py` existing, unused imports linger, and `README.md` instructs developers on Stage 2 SQLite setup.
- **Expected behavior:** Repository should contain no test logs/stray server scripts, dead placeholders, unused imports, or outdated setup instructions.
- **Reproduction steps / test evidence:** Directory listing of `origin_main_audit/backend/` and file inspection of `main.py:17`, `documents.py:3`, `app/evidence/__init__.py:1`, `README.md:1-56`.
- **Recommended fix:** Delete `uvicorn_test.py`, `uvicorn-test.log`, `uvicorn-test-error.log`, and `app/evidence/`; remove unused imports; update `README.md` for Alembic, PostgreSQL, OCR, and Stages 2–6.

---

## 14. Missing or incomplete features

### Gap 1 — Zero Authentication, Session Management, or RBAC
- **Severity:** Critical
- **Exact file and function:** `backend/app/main.py` (`create_app`) and all 8 files in `backend/app/api/routes/`.
- **Actual observed behavior:** 41 of 43 endpoints accept completely unauthenticated requests; `/observations/{id}/review` accepts status transitions with no authenticated `reviewer_id` user binding; `/standards/{id}/verify` relies on an optional static header secret disabled by default.
- **Expected behavior:** NHAI review workflows require authenticated user identities, RBAC roles (`reviewer`, `admin`, `readonly`), and server-derived `reviewed_by` / `uploaded_by` audit trails.
- **Reproduction steps / test evidence:** Inspection of all `@router.*` signatures across `app/api/routes/*.py`.
- **Recommended fix:** Implement JWT/OAuth2 or SSO authentication dependency, role guards for destructive routes (`DELETE`) and review/standards verification routes, and store authenticated user IDs in audit columns.

### Gap 2 — Asynchronous Job Queue & Persistent Job Tracking
- **Severity:** High
- **Exact file and function:** `backend/app/api/routes/documents.py` (`upload_document`), `backend/app/api/routes/extraction.py`, `backend/app/api/routes/validation.py`, and missing `jobs` model/route.
- **Actual observed behavior:** Multi-document uploads, Tesseract OCR, `pdfplumber` table extraction, entity extraction, and validation all run synchronously inside HTTP request lifetimes via `run_in_threadpool`; no `jobs` DB table or `GET /api/v1/jobs/{job_id}` endpoint exists.
- **Expected behavior:** Heavy PDF/OCR/extraction pipelines should enqueue persistent background jobs, return HTTP `202 Accepted` with `job_id`, and allow frontend polling via `GET /api/v1/jobs/{job_id}`.
- **Reproduction steps / test evidence:** Absence of `/jobs` route in `app/main.py` and synchronous `_extract_and_persist` execution inside `upload_document`.
- **Recommended fix:** Add a `processing_jobs` table, status enum (`queued`, `processing`, `completed`, `failed`), worker execution (FastAPI BackgroundTasks + DB worker or Celery/RQ/ARQ), and `GET /api/v1/jobs/{job_id}`.

### Gap 3 — Frontend–Backend API Contract & Schema Alignment
- **Severity:** High
- **Exact file and function:** `backend/app/api/routes/documents.py`, `projects.py`, `extraction.py`, `validation.py`, `observations.py`, `reports.py`, `backend/app/schemas/project.py` (`ProjectCreate`, lines 11–18).
- **Actual observed behavior:** Missing `GET /api/v1/config`, `GET /api/v1/documents/{document_id}/file` (PDF binary stream), `POST /api/v1/projects/{project_id}/documents` (upload straight into project), and project-scoped `GET /projects/{id}/extraction|findings|observations|reports`. `ProjectCreate` lacks typed fields for `nh_number`, `state`, `corridor_length_km`, `project_mode`, `consultant_name`, and `appraisal_status` required by the UI.
- **Expected behavior:** Backend API contracts should align directly with the frontend workflow or expose unified project-scoped endpoints and PDF streaming for split-pane evidence verification.
- **Reproduction steps / test evidence:** Direct comparison of `backend/app/api/routes/*.py` against `frontend/src/services/documentService.ts`, `projectService.ts`, `extractionService.ts`, and `CrossDocumentComparisonPage.tsx`.
- **Recommended fix:** Implement `GET /api/v1/config`, `GET /api/v1/documents/{id}/file` (with `Content-Disposition: inline` + traversal-safe file response), optional `project_id` on `POST /documents` plus `POST /projects/{id}/documents`, project-scoped aggregate query endpoints, and first-class project metadata fields.

### Gap 4 — Unverified Live OCR Binary & Unseeded Standards Registry
- **Severity:** High
- **Exact file and function:** `backend/app/document_processing/ocr_engine.py` (`TesseractOcrEngine.check_availability`), `backend/app/validation/domain_readiness.py` (`compute_domain_readiness`), `backend/app/models/standard_source.py`.
- **Actual observed behavior:** `tesseract` executable is missing locally (`available=False`), and `standards_sources` initializes empty with no verified IRC/MoRTH dataset; 4 of 6 engineering domains (`road_geometry`, `pavement_engineering`, `traffic_engineering`, `cost_boq_compliance`) cannot run standards checks and `drainage_hydraulics` / `structures_geotechnical` are permanently `HUMAN_REVIEW_REQUIRED` due to missing extraction schemas.
- **Expected behavior:** Production container must bundle `tesseract-ocr` + `eng` traineddata and verify real scanned DPR OCR, and curated, human-verified IRC/MoRTH clauses should be seedable through controlled migrations/admin tools.
- **Reproduction steps / test evidence:** `check_availability()` returned `available=False`; `test_real_tesseract_ocr_scanned_rotated_table_and_stage3` cannot execute without binary.
- **Recommended fix:** Containerize backend with `tesseract-ocr` installed, run real scanned-PDF integration tests in CI, and build an authenticated standards seeding/verification pipeline.

### Gap 5 — Project-Wide Observation & Report Aggregation
- **Severity:** Medium
- **Exact file and function:** `backend/app/observations/observation_service.py` (`generate_observations_for_document`), `backend/app/reports/assembler.py` (`assemble_report_payload`).
- **Actual observed behavior:** Observations and PDF/DOCX/Excel reports only query single `document_id` records; multi-document DPR projects (Main DPR + BOQ + Drawings + Cost Estimate) cannot export one consolidated project review report.
- **Expected behavior:** Both single-document and consolidated project-level observation/report generation should be supported.
- **Reproduction steps / test evidence:** Inspected `assembler.py:37-84` (`ValidationResultRecord.document_id == doc.id` and `ReviewObservationRecord.document_id == doc.id`).
- **Recommended fix:** Add `project_id` support to `ReviewObservationRecord` / `assemble_report_payload` and expose `/api/v1/projects/{project_id}/observations` and `/api/v1/projects/{project_id}/reports/{format}`.

### Gap 6 — No GitHub Actions CI or Deployment Manifests
- **Severity:** High
- **Exact file and function:** Missing `.github/workflows/*.yml`, `Dockerfile`, `render.yaml`, `Procfile`.
- **Actual observed behavior:** No automated build, lint, test, migration check, or PaaS deployment config exists in the repository.
- **Expected behavior:** CI should validate Python 3.11/3.12 dependency installation, Alembic migrations, full `pytest` (including OCR & PostgreSQL services), and frontend builds on every PR/push.
- **Reproduction steps / test evidence:** `Test-Path .github`, `render.yaml`, `Dockerfile`, `Procfile` all returned `False`.
- **Recommended fix:** Add `.github/workflows/backend-ci.yml` (with Postgres service + `tesseract-ocr` apt install), `.github/workflows/frontend-ci.yml`, and `Dockerfile` + `render.yaml`.

---

## 15. Critical risks

1. **Silent Runtime Failure in Production Deployment (Medium/Critical Likelihood — Critical Impact):**
   - *File/Function:* `app/document_processing/ocr_engine.py`, `app/core/config.py`, missing `Dockerfile`.
   - *Risk:* Standard Python cloud builds omit `tesseract-ocr`. Scanned NHAI DPR volumes will pass upload (`201 COMPLETED_WITH_WARNINGS`) with `needs_ocr=True` and `0` extracted characters, silently yielding `NOT_FOUND` extraction and `NOT_EVALUATED` validation unless operators inspect per-page warnings.
2. **Ephemeral Data Loss & SQLite Lock Contention (High Likelihood — Critical Impact):**
   - *File/Function:* `app/core/config.py` (`database_url`, `upload_storage_dir`), `app/core/database.py`.
   - *Risk:* Deploying without managed PostgreSQL + persistent disk/object storage causes all uploaded PDFs (`data/uploads`) and SQLite rows to vanish on container restart/redeploy; multi-worker traffic on SQLite risks write locks.
3. **Unauthenticated Destructive & Compliance-Tampering Surface (High Likelihood — Critical Impact):**
   - *File/Function:* `app/api/routes/*.py`.
   - *Risk:* Public exposure of `DELETE /documents/{id}`, `DELETE /projects/{id}`, `POST /standards`, and `PATCH /observations/{id}/review` without auth allows anyone to delete DPRs or forge review approvals.
4. **Reverse-Proxy Request Timeouts (`504 Gateway Timeout`) on Large DPR Volumes (High Likelihood — High Impact):**
   - *File/Function:* `app/api/routes/documents.py` (`upload_document`), `extraction.py`, `validation.py`.
   - *Risk:* Processing 200+ page DPRs with OCR + `pdfplumber` inline during HTTP `POST` exceeds typical 30–100s PaaS timeouts.
5. **Local Branch Divergence & Broken Un-synchronized Environment (Immediate Operational Risk — High Impact):**
   - *File/Function:* Host Python 3.12 packages & local branch `frontend` (`842d2fe`) vs `origin/main` (`a6a5689`).
   - *Risk:* Developing/testing on the currently checked-out `frontend` branch misses all Stages 3–6 backend commits, and running against non-venv Python fails startup on `openpyxl`.

---

## 16. Prioritized remediation roadmap

### Phase B2 — Immediate Environment, Packaging & Boot Hardening (Priority P0)
1. **Sync Repository & Environment:** Merge/rebase `origin/main` (`a6a5689`) cleanly with `frontend` so one unified codebase is active; build a dedicated Python 3.11/3.12 `.venv` strictly from `backend/requirements.txt`, and verify `from app.main import app` + full `/openapi.json` + all 25 test files pass without collection errors.
2. **Decouple Eager Report Imports (`app/reports/report_service.py`):** Move renderer imports inside `generate_report_bytes()` so optional report format failures never prevent core API startup.
3. **Clean Repository Hygiene:** Remove `uvicorn_test.py`, `uvicorn-test.log`, `uvicorn-test-error.log`, `app/evidence/__init__.py`, unused imports, and update `README.md`.

### Phase B3 — Security, Async Processing & Infrastructure Readiness (Priority P1)
4. **Implement Authentication & RBAC:** Add token/JWT auth dependency + role enforcement across `documents`, `projects`, `observations/{id}/review`, and `standards` (making standards verification mandatory via authenticated admin role rather than optional shared token).
5. **Add Asynchronous Job Pipeline:** Create `processing_jobs` table, background execution worker, `HTTP 202` upload/extraction/validation trigger mode, and `GET /api/v1/jobs/{job_id}` polling endpoint.
6. **Verify External Runtime Dependencies & Storage:** Run `test_phase_e_postgres_integration.py` against an actual PostgreSQL instance and run `test_real_tesseract_ocr_scanned_rotated_table_and_stage3` with real `tesseract.exe` / `tesseract-ocr`; migrate file storage abstraction toward persistent volume or S3-compatible object storage.
7. **Containerize & Add CI/CD:** Create `backend/Dockerfile` (including `tesseract-ocr` + `tesseract-ocr-eng`), `render.yaml` (Postgres + backend service + persistent disk), and `.github/workflows/backend-ci.yml` + `frontend-ci.yml`.

### Phase B4 — Frontend–Backend Contract & Engineering Scope Completion (Priority P2)
8. **Close Frontend API Gaps:** Implement `GET /api/v1/config`, `GET /api/v1/documents/{id}/file` (PDF streaming), `POST /api/v1/projects/{id}/documents` (direct project upload), project-scoped `extraction`/`findings`/`observations`/`reports`, and typed NHAI project metadata fields (`nh_number`, `state`, `corridor_length_km`, `project_mode`, `consultant_name`, `appraisal_status`).
9. **Fix Project Validation Persistence Scope:** Separate project-level validation runs from single-document `ValidationResultRecord` overwrites.
10. **Strict Upload Hygiene & Expanded Extraction/Standards:** Remove `application/octet-stream` allowance, expand prose cost head patterns, extract geometric/geotechnical/hydrological entities, and curate an audited, human-verified IRC/MoRTH starter dataset for `standards_sources`.

---

## Backend Readiness Score: **58 / 100**

| Evaluation Category | Weight | Score | Rationale |
|---|---:|---:|---|
| Architecture & Code Hygiene | 10 | **7** | Clean layered structure; penalized for eager renderer import crash, obsolete `app/evidence/`, stray `uvicorn_test*` files, and stale `README.md`. |
| API Completeness & Contract Alignment | 15 | **7** | 43 documented routes across Stages 2–6 + Projects + Standards; penalized for missing `/config`, `/file`, `/jobs/{id}`, direct project upload, and project-level extraction/findings/report APIs. |
| Database, Persistence & Migrations | 15 | **11** | Solid 9-table ORM, proper FKs/cascades, 4-step Alembic migrations with SQLite FK safeguards; penalized for unverified live Postgres execution, SQLite concurrency risk, and single-doc overwrite on project validation. |
| PDF Processing & OCR | 15 | **10** | Streaming 64KB validation, PyMuPDF/pdfplumber isolation, region OCR design & layout filtering; penalized because live `tesseract` binary is absent/unverified and `application/octet-stream` MIME is accepted. |
| Engineering Extraction & Validation Engine | 15 | **10** | Honest deterministic extraction/rules, unit normalization, mandatory `VERIFIED` source gate, confidence downgrade; penalized for limited domain coverage, narrow prose cost headings, and empty initial standards registry. |
| Evidence, Observations & Reporting | 10 | **8** | Strong provenance linking, review state machine, Excel injection safety & disclaimers; penalized for document-only scoping and unverified local PDF/Excel rendering. |
| Security, Auth & Reliability | 10 | **3** | Path traversal, upload cap, and secret masking work; severely penalized for zero user auth/RBAC on 41/43 routes and synchronous HTTP execution of heavy PDF/OCR workloads. |
| CI/CD, Testing & Deployment Readiness | 10 | **2** | Strong unit test codebase and clean `compileall`; severely penalized for zero `.github/workflows`, zero `render.yaml`/`Dockerfile`/`Procfile`, and broken host package environment (`openpyxl`/`reportlab`/`psycopg` missing; 16/25 test files blocked). |
| **Total Readiness Score** | **100** | **58** | **Functional deterministic core MVP requiring environment/CI setup, auth, async jobs, OCR/Postgres verification, and frontend contract closure before production deployment.** |
