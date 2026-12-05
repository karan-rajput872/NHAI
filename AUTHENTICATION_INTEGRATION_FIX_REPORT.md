# DPR SENTRY — Authentication Integration Fix Report (PHASE AUTH-01)

## 1. Authentication Architecture Found

- **Provider & Mechanism:** Custom FastAPI + PyJWT (`HS256`) + Argon2id (`pwdlib`) + SQLAlchemy `UserRecord` (`users` table). **Supabase Auth is not used.**
- **Bearer Token Requirement:** `backend/app/core/auth.py` uses `HTTPBearer(auto_error=False)`. Missing or non-`Bearer` `Authorization` headers raise `HTTP 401` with `detail: "Authentication credentials were not provided."` and `WWW-Authenticate: Bearer`.
- **JWT Validation & TTL:** `decode_access_token` (`backend/app/core/security.py`) validates `HS256` signature against `settings.resolved_jwt_secret`, enforces `["sub", "exp", "iat"]` claims (default TTL: `30` minutes via `ACCESS_TOKEN_EXPIRE_MINUTES`), and `get_current_user` verifies the user exists in `users` and has `is_active=True`.
- **Route Protection Scope:** Authentication is applied per endpoint/router via FastAPI dependencies (not global middleware):
  - **Public endpoints:** `GET /api/v1/health`, `GET /api/v1/health/live`, `GET /api/v1/health/ready`, `POST /api/v1/auth/login`, `POST /api/v1/auth/guest`.
  - **Upload endpoints:** Both `POST /api/v1/documents` (`upload_document`) and `POST /api/v1/documents/process` (`process_document`) require `Depends(require_engineer_or_admin)` (`ADMIN` or `ENGINEER` role; `REVIEWER` is rejected with `403 Forbidden`). `POST /api/v1/documents` also enforces `require_project_access(..., write=True)` when `project_id` is supplied.
  - **Project & Document isolation:** `backend/app/core/authorization.py` scopes read/write access by `owner_user_id == user.id`, explicit `ProjectMembershipRecord`, or `ADMIN` role.
- **CORS Configuration:** `backend/app/main.py` configures `CORSMiddleware` with `allow_origins=settings.cors_origin_list`, `allow_origin_regex=settings.cors_origin_regex.strip() or None`, `allow_credentials=False`, `allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"]`, `allow_headers=["*"]`, and `expose_headers=["Content-Disposition"]`. Because Bearer tokens use the `Authorization` header (not cookies), `allow_credentials=False` + `allow_headers=["*"]` is compatible with cross-origin preflight and authenticated requests.

---

## 2. Exact Root Cause

All five PDF uploads failed with `"Authentication credentials were not provided."` (`HTTP 401` from `backend/app/core/auth.py:30`) due to four compounding frontend-backend integration defects:

1. **Unauthenticated Upload Requests Dispatched Without Credentials:**
   `processDocumentWithProgress` in `frontend/src/services/documentService.ts` only set `Authorization: Bearer <token>` conditionally (`if (token)`), and `DprSessionContext.uploadDocumentsBatch` / `DocumentUploadModal` never checked for an active token before firing sequential `POST /api/v1/documents/process` XHR requests. Whenever `window.sessionStorage` lacked `dpr_access_token`, all five files were uploaded without an `Authorization` header and rejected by the backend with `401`.
2. **Disabled Sign-In Route & Fragile One-Shot Guest Fallback:**
   Commit `ac96709` redirected `/login` to `/dashboard` (`frontend/src/App.tsx`), removed `Sign in` / `Sign out` controls from `Topbar.tsx` and `Sidebar.tsx`, and relied exclusively on a one-shot background `POST /api/v1/auth/guest` call in `DprSessionContext.tsx`. If a user uploaded before guest initialization completed, if `/auth/guest` failed (e.g., against an older backend deployment without `/auth/guest` or under rate-limiting — `guestInitRef.current` was never reset on error), or if the user needed to sign in with a real account, there was no token and no reachable sign-in UI or prompt.
3. **Expired/Invalid Session (`401`) Desynchronization & Batch Cascade Failures:**
   When any `fetch` (`api.ts`) or `XMLHttpRequest` (`documentService.ts`) call received `401`, `clearAuthToken()` removed `dpr_access_token` from `sessionStorage` silently without notifying `DprSessionContext`. `currentUser` remained stale in React state, and in a 5-file batch upload, a `401` on file #1 cleared the token and allowed files #2–#5 to continue firing with no `Authorization` header (producing `"Authentication credentials were not provided."`), with no sign-in prompt or graceful pause.
4. **Split Upload Transport & Unprotected Initial Queries:**
   `documentService.ts` implemented its own raw `XMLHttpRequest` transport separate from `api.ts` (`requestJson`/`requestBlob`), and `ProjectsPage.tsx` / `ProjectDetailsPage.tsx` did not gate project queries on `Boolean(currentUser)`, allowing unauthenticated `401` calls before session initialization. Additionally, `signOut()` did not clear in-memory `processedDocs`/`managedDocs` or full React Query cache, risking cross-user session leakage in the same tab.

---

## 3. Backend Files Inspected

- `backend/app/main.py`
- `backend/app/core/config.py`
- `backend/app/core/auth.py`
- `backend/app/core/authorization.py`
- `backend/app/core/security.py`
- `backend/app/core/auth_cli.py`
- `backend/app/core/database.py`
- `backend/app/core/migrations.py`
- `backend/app/core/rate_limit.py`
- `backend/app/api/routes/auth.py`
- `backend/app/api/routes/documents.py`
- `backend/app/api/routes/projects.py`
- `backend/app/api/routes/extraction.py`
- `backend/app/api/routes/validation.py`
- `backend/app/api/routes/observations.py`
- `backend/app/api/routes/reports.py`
- `backend/app/api/routes/reviews.py`
- `backend/app/api/routes/risks.py`
- `backend/app/api/routes/standards.py`
- `backend/app/api/routes/users.py`
- `backend/app/api/routes/admin_storage.py`
- `backend/app/api/routes/health.py`
- `backend/app/models/user.py`
- `backend/app/schemas/user.py`
- `backend/app/schemas/document.py`
- `backend/app/services/auth_service.py`
- `backend/.env.example`

---

## 4. Frontend Files Modified

- `frontend/src/services/api.ts` — Added `subscribeToUnauthorized` / `handleUnauthorizedResponse`, unified `requestFormDataWithProgress` (sharing Bearer token injection from `sessionStorage`, preflight auth check, 401 session invalidation, HTML/JSON error parsing, and CORS/network classification), and added missing-token preflight guard in `processDocument`.
- `frontend/src/services/documentService.ts` — Refactored `processDocumentWithProgress` to use `requestFormDataWithProgress` from `api.ts` (so upload and retry use the same authenticated API client) and added safe `import.meta.env` access.
- `frontend/src/context/DprSessionContext.tsx` — Added `isAuthenticated`, `authError`, `clearAuthError`, `startGuestSession`; subscribed to `401` unauthorized events to clear user/document/query state on expiry; prevented silent auto-guest overwrite after explicit sign-out or `401` expiry; added pre-upload auth guard and `401` batch-abort handling in `uploadDocumentsBatch` (plus deduplicating retries in `managedDocs`); cleared user-scoped `processedDocs`, `managedDocs`, `activeProjectId`, and React Query cache on `signOut` and user switches.
- `frontend/src/App.tsx` — Restored `<Route path="/login" element={<LoginPage />} />`.
- `frontend/src/pages/LoginPage.tsx` — Added `authError` display, redirect-back support (`location.state?.from`), and optional `"Continue with Isolated Guest Workspace"` button without hardcoding any credentials.
- `frontend/src/components/layout/Topbar.tsx` — Restored `"Sign in"` link when unauthenticated and `"Sign out"` button alongside user name/role when authenticated.
- `frontend/src/components/Sidebar.tsx` — Added `"Sign In"` navigation item when `!isAuthenticated`.
- `frontend/src/components/documents/DocumentUploadModal.tsx` — Added clear sign-in prompt banner (`Sign in` + `Guest Workspace` actions) when authentication is missing/expired, role warning for non-`ENGINEER`/`ADMIN` roles (e.g., `REVIEWER`), and disabled upload/retry actions while unauthenticated.
- `frontend/src/pages/DocumentUploadPage.tsx` — Added page-level authentication-required banner with `"Sign in"` and `"Start Guest Workspace"` actions.
- `frontend/src/pages/OverviewPage.tsx` — Replaced infinite `"Initializing guest workspace..."` spinner when signed out/expired with a clear `"Authentication required"` state offering `"Sign in"` and `"Start Guest Workspace"`.
- `frontend/src/pages/ProjectsPage.tsx` — Gated `projects` query on `Boolean(currentUser)` with user-scoped `queryKey` and added sign-in empty state.
- `frontend/src/pages/ProjectDetailsPage.tsx` — Gated `project` query on `Boolean(currentUser)` with user-scoped `queryKey`.
- `frontend/src/pages/RiskIntelligencePage.tsx` — Added `"Sign in"` link to the unauthenticated `401` fallback state.
- `frontend/tests/authClient.test.mjs` *(new)* — Added unit tests covering Bearer header attachment, unauthenticated upload rejection, `401` expiry handling, and authenticated retry.

---

## 5. Backend Files Modified

- `backend/app/core/auth_cli.py` — Added `create-user` CLI subcommand to safely provision scoped non-admin accounts (e.g., `ENGINEER` demonstration accounts) interactively or via `--password-env` without hardcoding credentials or creating a shared admin token.
- `backend/tests/test_auth_upload_flow.py` *(new)* — Added end-to-end tests covering unauthenticated rejection (`401`), 5-PDF authenticated upload (`/process` + `/documents`), retry after expiry, invalid/expired token rejection (`401`), unauthorized `REVIEWER` role denial (`403`), cross-user project/document isolation (`403`), and CORS preflight headers.

*(All existing backend authentication dependencies, JWT validation, and authorization/ownership checks remain strictly intact.)*

---

## 6. Authentication Provider Configuration & Controlled Demo Account Setup

### Required Backend Environment Variables (`backend/.env`)
- `APP_ENV=production` (or `development` locally)
- `JWT_SECRET_KEY=<cryptographically random string >= 32 chars>` *(mandatory in production; if unset in dev, each process generates an ephemeral key that invalidates tokens across restarts/workers)*
- `JWT_ALGORITHM=HS256`
- `ACCESS_TOKEN_EXPIRE_MINUTES=30`
- `CORS_ORIGINS=https://highwayauthority.vercel.app` *(plus `http://localhost:5173,http://127.0.0.1:5173` for local dev)*
- `DATABASE_URL=<PostgreSQL URL in production, or migrated SQLite URL locally>`
- `REQUIRE_POSTGRES_IN_PRODUCTION=true` *(recommended on Render)*

### Required Frontend Environment Variables (`frontend/.env` / Vercel)
- `VITE_API_BASE_URL=https://dpr-intelligence-api.onrender.com/api/v1` *(or `http://127.0.0.1:8000/api/v1` locally)*
- `VITE_MAX_UPLOAD_SIZE_MB=25`

### Emergency Controlled Demonstration Account Setup (Step 5)
No credentials or tokens are stored in source control or frontend code. To provision a real, scoped `ENGINEER` demonstration account in an Alembic-migrated database:

1. Ensure migrations are at head (`0009_phase_j_engineering_intelligence`):
   ```powershell
   alembic upgrade head
   ```
2. Provision a scoped `ENGINEER` demo account via the backend CLI (prompts securely or reads from an operator-set environment variable):
   ```powershell
   $env:DEMO_ACCOUNT_PASSWORD = "<strong-unique-password>"
   python -m app.core.auth_cli create-user --email demo.nhai@nhai.gov.in --full-name "NHAI Demo Engineer" --role ENGINEER --password-env DEMO_ACCOUNT_PASSWORD
   Remove-Item Env:DEMO_ACCOUNT_PASSWORD
   ```
3. Sign in at `/login` (or `POST /api/v1/auth/login`) with that account and create the dedicated demonstration project workspace (e.g., `NH-753B Hackathon Demo Workspace`).
4. **Access Boundaries Verified:** Because the account role is `ENGINEER` (never `ADMIN`), `authorization.py` restricts it strictly to projects and documents it owns or has explicit `ProjectMembershipRecord` access to, and denies (`403`) access to `/api/v1/users`, `/api/v1/admin/*`, and any other user's workspaces.

---

## 7. Test Results

1. **Frontend Production Build (`npm --prefix NHAI\frontend run build` -> `tsc -b && vite build`):**
   - **Result:** Exit `0` (`1689` modules transformed, `dist/assets/index-EvrWR04c.js 382.83 kB`, `0` TypeScript/Vite errors).
2. **Frontend Unit Tests (`node --experimental-strip-types --test NHAI\frontend\tests\apiUtils.test.mjs NHAI\frontend\tests\authClient.test.mjs`):**
   - **Result:** **`11 passed, 0 failed`** (`7` in `apiUtils.test.mjs` + `4` in `authClient.test.mjs`).
3. **Backend Full Regression Suite (`NHAI\backend\.venv\Scripts\python.exe -m pytest NHAI\backend\tests -v --tb=short -q`):**
   - **Result:** **`147 passed, 2 skipped, 0 failed`** (`106.33s`).
   - Skipped (pre-existing environment prerequisites): `test_ocr.py` (Tesseract binary not installed locally) and `test_phase_e_postgres_integration.py` (`TEST_POSTGRES_URL` unset).
4. **Auth & Upload Matrix Coverage (`test_auth_upload_flow.py`):**
   - **A. Unauthenticated upload:** All 5 synthetic PDFs returned `401` (`"Authentication credentials were not provided."`, `WWW-Authenticate: Bearer`) with `0` rows persisted in `documents`.
   - **B. Authenticated upload:** Demo `ENGINEER` login (`200`), demo project creation (`201`), and all 5 synthetic DPR SENTRY PDFs succeeded (`200` on `/documents/process`, `201` on `/documents`).
   - **C. Retry:** Failed upload with expired token (`401`) followed by fresh login and retry succeeded (`200`).
   - **D. Invalid/expired token:** Malformed JWT, wrong signing secret, and expired JWT (`expires_minutes=-5`) all returned `401` (`"Invalid or expired authentication token."`).
   - **E. Unauthorized role & cross-user isolation:** `REVIEWER` denied (`403`) on `/documents/process` and `/documents`; second `ENGINEER` denied (`403`) on demo workspace/documents; demo `ENGINEER` denied (`403`) on `/admin/diagnostics` and `/users`.
   - **CORS preflight:** `OPTIONS /api/v1/documents/process` returned `200` with `access-control-allow-origin: http://localhost:5173` and `authorization` in `access-control-allow-headers`.
5. **CLI Provisioning Check (`app.core.auth_cli.create_user_cli`):**
   - **Result:** Exit `0` (`Created ENGINEER account id=0282fdbd-eb91-4977-88d5-693779bfb706 email=demo.hackathon@nhai.gov.in` in isolated SQLite test DB).

---

## 8. Actual Upload Result (Five NH-753B Sample PDFs)

Verified against an isolated FastAPI `TestClient` instance with an authenticated `ENGINEER` account (`demo.nhai@nhai.gov.in`) and scoped demo workspace (`NH-753B DPR Demo Workspace`):

- **Unauthenticated control check (`NH 753B Draft DPR (Main Report)-R1.pdf`):** `HTTP 401` (`"Authentication credentials were not provided."`)
- **Authenticated uploads (all 5 sample PDFs):**
  1. `NH 753B Draft DPR (Main Report)-R1.pdf` — `POST /api/v1/documents/process` -> **`200`** (`77` pages, `101,369` chars); `POST /api/v1/documents` -> **`201`** (`status=completed_with_warnings`, `id=58299c83-cc5e-4028-a5dd-495b031b7ef1`)
  2. `Schedule A (NH-753B).pdf` — `POST /api/v1/documents/process` -> **`200`** (`19` pages, `27,609` chars); `POST /api/v1/documents` -> **`201`** (`status=completed_with_warnings`, `id=db33dbe8-efc9-46df-9c40-df9e325b5ee2`)
  3. `Schedule B (NH-753B).pdf` — `POST /api/v1/documents/process` -> **`200`** (`61` pages, `116,928` chars); `POST /api/v1/documents` -> **`201`** (`status=completed_with_warnings`, `id=6368e29e-edda-4bb3-8a4d-4846aa3a28ae`)
  4. `Schedule C (NH-753B).pdf` — `POST /api/v1/documents/process` -> **`200`** (`24` pages, `46,498` chars); `POST /api/v1/documents` -> **`201`** (`status=completed_with_warnings`, `id=1b57c815-ff23-4a50-9a18-d65a17743111`)
  5. `Schedule D (NH-753B).pdf` — `POST /api/v1/documents/process` -> **`200`** (`12` pages, `23,853` chars); `POST /api/v1/documents` -> **`201`** (`status=completed_with_warnings`, `id=1966154b-a420-42d8-be6f-8de9ec140e45`)

---

## 9. Remaining Production Blockers

1. **Local SQLite Database Schema Drift (`backend/data/dpr_intelligence.db`):**
   Inspection via `python -m app.core.migrations` showed the existing local SQLite file matches `0004_phase_d_layout_metadata` (pre-dating `users` in `0005_phase_f_authentication_rbac`) and has no `alembic_version` table. Running the local backend against that file without stamping and upgrading (`python -m app.core.migrations --stamp` then `alembic upgrade head`) will fail on `/auth/login` and `/auth/guest` due to the missing `users` table.
2. **External Render / Vercel Deployment Synchronization:**
   Both the updated frontend build and the backend (including `POST /api/v1/auth/guest` and `POST /api/v1/auth/login`) must be deployed to Vercel and Render with `JWT_SECRET_KEY`, `CORS_ORIGINS`, and Alembic migrations at head (`0009`) before live production browser testing can succeed.
3. **Browser E2E Against Live Hosted URLs:**
   All automated tests above ran locally against `TestClient` and mocked XHR/fetch; live browser verification against the deployed Render + Vercel endpoints remains pending deployment.
4. **OCR / PostgreSQL Environment Prerequisites (Out of Scope for AUTH-01):**
   Tesseract OCR binary (`test_ocr.py`) and live PostgreSQL (`TEST_POSTGRES_URL`) remain unconfigured in this local environment.
