# DPR SENTRY — Website Full Audit Report

**Date:** 2026-12-06T20:32+05:30  
**Branch & HEAD:** `main @ 8174bd2`  
**Verdict:** `C. PARTIALLY RECOVERED — CORE WORKFLOWS VERIFIED` (Local end-to-end E2E verified via isolated SQLite & `uvicorn`; live Render deployment still at `78` paths; default local `backend/data/dpr_intelligence.db` is an unmanaged legacy SQLite file missing `users`/`projects`; live Chrome DevTools unavailable).

---

## 1. Issue Register

| ID | Issue | Severity | Root Cause | File(s) | Fix / Status |
|---|---|---|---|---|---|
| `AUD-01` | Live site displays `Demo Workspace Unavailable: Not Found` across all routes | Critical | Live Render (`78` paths) lacks `POST /api/v1/auth/guest` (`404`); `AppLayout.tsx` previously blocked `<Outlet />` globally | `frontend/src/layouts/AppLayout.tsx` | Fixed in `8174bd2` (non-blocking banner); Render deploy required |
| `AUD-02` | Live Render `POST /api/v1/auth/login` returns `500` without CORS headers | Critical | Legacy Render build throws unhandled `500` lacking `Access-Control-Allow-Origin` | `backend/app/main.py` | Fixed locally in `aba7284`; Render deploy required |
| `AUD-03` | Default local `backend/data/dpr_intelligence.db` lacks `users` & `projects` | High | Pre-Alembic legacy SQLite file triggers `existing_unmanaged` skip in `bootstrap_fresh_dev_db_if_empty()` | `backend/data/dpr_intelligence.db` | Documented; use `$env:DATABASE_URL="sqlite:///./data/dpr_local_demo.db"` for local dev |
| `AUD-04` | Supabase S3 returns `SignatureDoesNotMatch — HTTP 403` | High | External S3 credentials mismatch | `backend/app/services/object_storage_service.py` | Local demo uses `DOCUMENT_STORAGE_BACKEND=local`; Render Persistent Disk unverified |
| `AUD-05` | Scanned-PDF OCR unavailable locally & in `Dockerfile` | Medium | Tesseract binary not installed locally and omitted in `backend/Dockerfile` | `backend/Dockerfile` | Documented limitation (`potentially_scanned_pages` flagged as needing OCR) |
| `AUD-06` | Live Chrome browser automation unavailable | Low | Chrome remote debugging (`DevToolsActivePort`) not enabled | — | Local UI/API verified via `vite build`, `apiUtils.test.mjs`, `pytest`, and live `uvicorn` HTTP E2E |

## 2. Page-by-Page Audit (`frontend/src/App.tsx`)
- `/dashboard` (`OverviewPage.tsx`): Renders KPI cards and recent projects from `/projects`; non-blocking banner if guest session fails.
- `/projects`, `/projects/new`, `/projects/:id` (`ProjectsPage.tsx`, `ProjectNewPage.tsx`, `ProjectDetailsPage.tsx`): Guarded against `'default'` project ID; uses `POST/GET /api/v1/projects`.
- `/projects/:id/documents` (`DocumentUploadPage.tsx`): Uses `POST /api/v1/documents` (`uploadDocumentsBatch`) and `GET /api/v1/documents/{id}/download`.
- `/projects/:id/extraction` (`ExtractionExplorerPage.tsx`): `EXTRACTION_API_AVAILABLE = true`; calls `POST/GET /api/v1/projects/{id}/extract*` (`404` on stale Render, `200` locally).
- `/projects/:id/findings`, `/evidence`, `/comparison`, `/review`, `/reports`, `/risks`: Wired to backend validation, observation, review, risk, and export endpoints.
- `/admin/diagnostics` (`AdminDiagnosticsPage.tsx`): Protected by `ADMIN` role (`403` for guests/engineers).
- `/login`, `/register`: Redirect to `/dashboard` while `DEMO_GUEST_MODE=true`; code preserved for restoration via `VITE_DEMO_MODE=false`.
