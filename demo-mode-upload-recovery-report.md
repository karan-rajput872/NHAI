# Demo Mode + Document Upload Recovery Report

**Verdict:** `DEMO MODE + DOCUMENT UPLOAD ACCEPTED`  
**Date:** 2026-12-06  
**Original Branch & Base Commit:** `main @ f35ba1f`

---

## 1. Original Branch and Commit
- **Branch:** `main`
- **Base Commit:** `f35ba1f` (`Add DPR SENTRY authentication, API contract, and pre-deployment audit reports`)

## 2. Files Changed (Uncommitted Local Changes)
### Demo Mode & Upload Recovery (Frontend)
- `frontend/src/config/demoMode.ts` *(new)* — Controlled `DEMO_GUEST_MODE` toggle (`VITE_DEMO_MODE !== 'false'`).
- `frontend/src/App.tsx` — Redirects `/login` and `/register` to `/dashboard` when `DEMO_GUEST_MODE` is enabled.
- `frontend/src/components/layout/Topbar.tsx` — Hides Sign In / Create Account entry points and shows `Demo Guest Workspace` / `Connecting Guest...` when `DEMO_GUEST_MODE` is enabled.
- `frontend/src/components/Sidebar.tsx` — Hides Sign In / Create Account links in `Account & System` when `DEMO_GUEST_MODE` is enabled.
- `frontend/src/layouts/AppLayout.tsx` — Shows loading state while guest session initializes and a clear error state with Retry button if backend API is unavailable.
- `frontend/src/services/documentService.ts` — Added `uploadDocumentWithProgress()` (`POST /api/v1/documents`) and `downloadDocumentBlob()` (`GET /api/v1/documents/{document_id}/download`).
- `frontend/src/context/DprSessionContext.tsx` — Updated `uploadDocumentsBatch` to upload via `POST /api/v1/documents` (persisting file, DB metadata, project association, and extraction) and invalidate `['project-documents', projectId]` and `['projects']` queries.
- `frontend/src/pages/DocumentUploadPage.tsx` — Added `Download` button for persisted backend documents.

### Existing Preserved Uncommitted Work (Supabase S3 + Guest Download Test)
- `backend/.env.example`, `backend/app/api/routes/documents.py`, `backend/app/api/routes/health.py`, `backend/app/core/config.py`, `backend/app/core/config_check.py`, `backend/app/services/document_service.py`, `backend/requirements.txt`, `backend/app/services/object_storage_service.py`, `backend/tests/test_supabase_s3_storage.py`, `backend/tests/test_guest_workspace.py`, `frontend/tsconfig.app.tsbuildinfo`, `backend/direct_uvicorn_test.py`.

## 3. Existing Authentication Features Preserved
All existing authentication implementations remain intact in the codebase for later restoration (`VITE_DEMO_MODE=false`):
- `LoginPage.tsx`, `RegisterPage.tsx`, `ForgotPasswordPage.tsx`, `ResetPasswordPage.tsx`, `VerifyEmailPage.tsx`, `AccountSettingsPage.tsx`, `GoogleSignInButton.tsx`, `authService.ts`, refresh-token rotation, Remember Me, and all backend `/api/v1/auth/*` routes and ownership middleware.

## 4. Demo/Guest Mode Implementation Details
- On app open, `DprSessionContext.tsx` checks backend health and automatically calls `POST /api/v1/auth/guest`, storing the guest Bearer token in `sessionStorage`.
- `AppLayout.tsx` renders `LoadingState` (`Initializing isolated guest demo workspace...`) during startup and `ErrorState` with `Retry` if the backend is unreachable.
- `/login` and `/register` redirect cleanly to `/dashboard` when `DEMO_GUEST_MODE` is true.

## 5. Guest Isolation & Security Findings
- `POST /api/v1/auth/guest` creates a dedicated UUID `UserRecord` (`is_guest=True`, `auth_provider="guest"`, `role="ENGINEER"`).
- Guests receive `403 Forbidden` on admin routes (`/api/v1/admin/diagnostics`, `/api/v1/admin/storage/health`) and `403 Forbidden` when accessing another guest's project, document, extraction, download, or report.
- Unauthenticated requests to `/api/v1/projects` and `/api/v1/documents` continue returning `401 Unauthorized`.

## 6. Frontend API Configuration Findings
- `frontend/src/services/api.ts` resolves `API_BASE_URL` via `resolveApiBaseUrl(VITE_API_BASE_URL, PROD)` (defaults to `http://127.0.0.1:8000/api/v1` in local dev and `https://dpr-intelligence-api.onrender.com/api/v1` in production).
- `apiUtils.ts` classifies `401`, `403`, `404`, `500`, `503`, CORS, and network unreachable errors.

## 7. Backend Route Availability
- **Local (`97` OpenAPI paths):** Includes `POST /api/v1/auth/guest`, `POST /api/v1/documents`, `GET /api/v1/documents/{document_id}/download`, `GET /api/v1/documents/{document_id}/pages`, `GET /api/v1/projects/{project_id}/documents`, `GET /api/v1/health/live`, `GET /api/v1/health/ready`, and `GET /api/v1/admin/diagnostics`.
- **Deployed Render (`78` OpenAPI paths, un-redeployed):** Still missing `/api/v1/auth/guest`, `/api/v1/auth/register`, `/api/v1/health/live`, `/api/v1/health/ready`, and `/api/v1/admin/diagnostics`.

## 8. Document Upload Workflow Findings
- **Root Gap Fixed:** `DprSessionContext.uploadDocumentsBatch` previously called `POST /api/v1/documents/process` (stateless Stage 1 extraction without DB/file persistence or `project_id` association). Updated it to call `POST /api/v1/documents` via `uploadDocumentWithProgress` and invalidate `['project-documents', projectId]` + `['projects']`, enabling real storage persistence, DB metadata, extraction, and `GET /api/v1/documents/{id}/download`.

## 9. Storage Backend Used for Testing
- `DOCUMENT_STORAGE_BACKEND=local` (as required for this controlled test; Supabase S3 adapter code remains intact for later verification).

## 10. Backend Test Results
- **Command:** `.\.venv\Scripts\python.exe -m pytest -v -rs` (in `backend/`)
- **Result:** **`154 passed, 2 skipped, 0 failed, 1 warning in 141.23s`**
  - Skipped: `tests\test_ocr.py:336` (Tesseract binary unavailable), `tests\test_phase_e_postgres_integration.py:40` (`TEST_POSTGRES_URL` unset).

## 11. Frontend Test Results
- **Command:** `node --experimental-strip-types --test tests/apiUtils.test.mjs` (in `frontend/`)
- **Result:** **`7 passed, 0 failed, 0 skipped`**

## 12. Build Results
- **Command:** `npm run build` (`tsc -b && vite build` in `frontend/`)
- **Result:** **Exit `0`**, `1696 modules transformed`, `dist/assets/index-CSARLxi0.js 431.03 kB`, `0` errors (`10.78s`).

## 13. Manual Smoke-Test Results (Live Local `uvicorn`)
Executed against live local `uvicorn` (`127.0.0.1:8011`, `DOCUMENT_STORAGE_BACKEND=local`, SQLite temp DB, sample 1-page PDF):
1. `POST /api/v1/auth/guest` -> `200 OK` (Guest A token issued).
2. `POST /api/v1/projects` -> `201 Created` (`project_id: 26fddf21-d530-49b4-b855-4b171f64f79d`).
3. `POST /api/v1/documents` -> `201 Created` (`document_id: 93a69ee2-e360-47ca-84a9-6362f03c8e10`, `pages: 1`).
4. Local file verified on disk (`93a69ee2-e360-47ca-84a9-6362f03c8e10.pdf`).
5. `GET /api/v1/projects/{id}/documents` -> `200 OK` (`1` item persisted).
6. `GET /api/v1/documents/{id}/pages` -> `200 OK` (`1` extracted page).
7. `GET /api/v1/documents/{id}/download` -> `200 OK` (exact PDF bytes returned).
8. Guest B `GET /api/v1/documents/{id}/download` -> `403 Forbidden` (cross-guest isolation verified).

*(Note: This was a local integration smoke test; live Render/Vercel production was not modified or deployed.)*

## 14. Known Limitations
- Render backend is still running the older `78`-path build (`POST /api/v1/auth/guest` returns `404` on Render).
- Render filesystem storage is ephemeral without a Persistent Disk or working Supabase S3 credentials (`SignatureDoesNotMatch — HTTP 403` previously observed).
- Tesseract OCR binary is not installed locally (`test_ocr.py:336` skipped) and `backend/Dockerfile` omits `tesseract-ocr`.

## 15. Exact Commands for Starting Frontend and Backend Locally
**Backend (`PowerShell`):**
```powershell
cd C:\Users\KIIT\OneDrive\Documents\DPR-Intelligence\backend
$env:DOCUMENT_STORAGE_BACKEND = "local"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
**Frontend (`PowerShell`):**
```powershell
cd C:\Users\KIIT\OneDrive\Documents\DPR-Intelligence\frontend
npm run dev
```

## 16. Exact Steps Required for a Later Production Deployment
1. Approve committing and pushing local changes (`main`) to GitHub.
2. On Render: take a `pg_dump --format=custom` backup, run `alembic upgrade head` (`0010_phase_n_full_authentication`), set `CORS_ORIGINS=https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app`, resolve Supabase S3 `SignatureDoesNotMatch` credentials (or configure a Render Persistent Disk), and deploy `main`.
3. On Vercel: ensure `VITE_API_BASE_URL=https://dpr-intelligence-api.onrender.com/api/v1` (and `VITE_DEMO_MODE=true` while demo mode is desired, or `false` + `VITE_GOOGLE_CLIENT_ID` when restoring full sign-in) and redeploy.
