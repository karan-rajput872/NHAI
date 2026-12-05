# DPR Intelligence — Complete Root-Cause Analysis

## 1. Executive Summary
- **Primary Root Cause (Live Production):** Render (`https://dpr-intelligence-api.onrender.com`) is running an older Phase J deployment (`78` OpenAPI paths vs `82` locally) and is missing `/api/v1/auth/guest`, `/api/v1/admin/diagnostics`, `/api/v1/health/live`, and `/api/v1/health/ready`.
- **Secondary Frontend Defects (Fixed Locally):**
  1. `DprSessionContext.tsx` silently swallowed `createGuestSession()` failures without exposing `authError` or `retryGuestSession`, leaving `OverviewPage.tsx` stuck on `"Initializing guest workspace..."` forever.
  2. `RiskIntelligencePage.tsx` fired 6 API calls to `/api/v1/projects/default/...` before `currentUser` initialized or when `projectId === 'default'`.

## 2. Root-Cause Mapping Table

| Problem | Reproduction | Exact Failing Layer | Root Cause | Evidence | Fix |
|---|---|---|---|---|---|
| 1. Overview stuck on `"Initializing guest workspace..."` | Live `GET /openapi.json` has `has_guest=False`; `DprSessionContext` catches error silently | Live Render deploy + `DprSessionContext.tsx` + `OverviewPage.tsx` | Render lacks `/auth/guest` (`404`); frontend lacked `authError` & retry state | Live probe `paths=78`, `MISSING_IN_PROD` includes `/api/v1/auth/guest` | Added `authError` + `retryGuestSession` in `DprSessionContext.tsx` & `OverviewPage.tsx`; redeploy Render |
| 2. Risk Intelligence `"Workspace session unavailable"` | `/projects/default/risks` called before token or with `'default'` | Live Render + `RiskIntelligencePage.tsx` | Missing guest JWT (`401`) + firing `/projects/default/...` | `RiskIntelligencePage.tsx:32,52,84` | Guard `projectId === 'default'` & wait for `currentUser`; redeploy Render |
| 3. All 5 PDF uploads fail (`"Authentication credentials were not provided."`) | `POST /api/v1/documents` without `Authorization: Bearer` | Live Render (`/auth/guest` `404` -> `getAuthToken() === null`) | Guest session failed to issue JWT on stale Render backend | Live probe `has_guest=False`; backend `get_current_active_user` | Redeploy Render from `main` so `/api/v1/auth/guest` issues guest JWT |
| 4. Admin Diagnostics `"Not Found"` | `GET /api/v1/admin/diagnostics` -> `404` | Live Render deployment drift | Render runs `78`-path Phase J build before Phase K added `/admin/diagnostics` | `MISSING_IN_PROD` includes `/api/v1/admin/diagnostics` | Redeploy Render (`ADMIN`-only `403` for guests preserved) |
| 5. Downstream modules incomplete | Dependent on guest JWT & project ID | Live Render + `projectId === 'default'` | Downstream cascade from missing `/auth/guest` & un-created project | `test_guest_workspace.py` passes locally (`146 passed`) | Redeploy Render & Vercel after approval |
