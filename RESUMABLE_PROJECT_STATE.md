# DPR SENTRY — Resumable Project State

1. **Project Objective:** AI-enabled DPR appraisal and engineering review platform for NHAI Innovation Hackathon 8.0.
2. **NHAI Problem Statement:** Ingest DPR PDFs & supporting schedules, extract structured engineering data with page provenance, validate against deterministic IRC/MoRTH rules, compare across documents, generate evidence-backed review findings, and export reports.
3. **System Architecture:** React 19 + TypeScript + Vite + Tailwind CSS (`frontend/`) -> FastAPI + Python 3.11 + SQLAlchemy + Alembic (`backend/`) -> PostgreSQL (prod) / SQLite (local/test) + Local/Supabase S3 storage.
4. **Technology Stack:** FastAPI `0.165.0`, SQLAlchemy `2.0.58`, Alembic `1.20.1`, PyMuPDF, pdfplumber, boto3 `1.44.19`, Node `v24.19.0`, Vite `6.4.6`.
5. **Accepted Phases A–M:** Standards Register, Source Verification, 16-rule deterministic RuleRegistry, Cross-Document matching (`CONFIDENT_MATCH`, `POSSIBLE_MATCH`, `AMBIGUOUS_MATCH`, `NO_MATCH`), Human Review workflow, Risk Intelligence, Analytics, PDF/DOCX/XLSX/JSON exports, and Observability.
6. **Existing Features:** Full auth (Email/Password, Google OIDC, Remember Me, Refresh Rotation, Guest Workspace), Demo/Guest mode toggle (`frontend/src/config/demoMode.ts`), DPR Projects, Multi-PDF upload/download, Extraction Explorer, Validation, Cross-Document Comparison, Review & Approval, Risk Intelligence, Admin Diagnostics.
7. **Current Database & Migration State:** Local Alembic head is `0010_phase_n_full_authentication (head)`; production PostgreSQL revision is unverified (`BLOCKED`).
8. **Authentication / Demo Mode:** `DEMO_GUEST_MODE` (`VITE_DEMO_MODE !== 'false'`) bypasses `/login` & `/register` to auto-initialize `POST /api/v1/auth/guest`; set `VITE_DEMO_MODE=false` + `VITE_GOOGLE_CLIENT_ID` / `GOOGLE_OAUTH_CLIENT_ID` to restore full sign-in.
9. **Storage Architecture:** `DOCUMENT_STORAGE_BACKEND=local` (default) or `supabase_s3` ([object_storage_service.py](file:///c:/Users/KIIT/OneDrive/Documents/DPR-Intelligence/backend/app/services/object_storage_service.py)); backward-compatible via `DocumentRecord.extraction_summary["storage"]`.
10. **Frontend/Backend API Contracts:** Local backend exposes `98` OpenAPI paths (`POST /api/v1/auth/guest`, `POST /api/v1/documents`, `GET /api/v1/documents/{id}/download`, `POST/GET /api/v1/projects/{id}/extract*`, etc.).
11. **Document Processing Flow:** `uploadDocumentsBatch` -> `POST /api/v1/documents` -> PDF validation -> storage (`local` or `supabase_s3`) -> PyMuPDF/pdfplumber extraction -> DB commit -> query invalidation.
12. **Engineering Validation Flow:** `POST /api/v1/projects/{id}/validate` -> deterministic RuleRegistry -> `ValidationResultRecord` with source references.
13. **Cross-Document Comparison Flow:** Evaluated via project validation & comparison routes (`CrossDocumentComparisonPage.tsx`).
14. **Observation Review Workflow:** `POST /api/v1/documents/{id}/observations/generate` -> `GET /observations` -> `POST /observations/{obs_id}/review`.
15. **Report Generation Flow:** `GET /api/v1/documents/{id}/reports/{pdf,docx,excel}` and `GET /api/v1/projects/{id}/reports/risk-register?format={json,xlsx,pdf}`.
16. **Test Results:** Backend `154 passed, 2 skipped, 0 failed`; Frontend `7 passed, 0 failed`; `vite build` exit `0` (`dist/assets/index-DQLEIRG4.js 431.31 kB`).
17. **Deployment Status:** Vercel has `a0b37aa`; Render (`https://dpr-intelligence-api.onrender.com`) is still on an older `78`-path build.
18. **Current Blockers:** Render deployment drift (`78` vs `98` paths), Supabase S3 `SignatureDoesNotMatch` (`HTTP 403`), unverified Render Persistent Disk & production DB revision, missing `tesseract-ocr`, no real NHAI sample PDFs in repo.
19. **Known Limitations:** Scanned-PDF OCR skipped locally and absent in `backend/Dockerfile`.
20. **Exact Next Task:** Deploy `main` to Render after PostgreSQL `pg_dump` backup + `alembic upgrade head` (`0010`), then verify `GET /openapi.json` (`98` paths) and `POST /api/v1/auth/guest` on Render.
