# API Offline Root-Cause and Resolution Report (Checkpoint 3)

## 1. Executive Summary
- **Checkpoint 3 Verdict:** `CHECKPOINT 3 ACCEPTED WITH DOCUMENTED LIMITATIONS`
- **System Stabilization Status:** `SYSTEM STABILIZED — EXTERNAL VERIFICATION PENDING`
- Local frontend/backend API connectivity, HTML-to-JSON protection, session restoration, CORS, error normalization, and contract mappings are verified. Live Render `/api/v1/health/ready` `404` is conclusively explained by Render running the Phase J revision (`78` OpenAPI paths vs `81` locally).

## 2. Baseline
- **Branch / Commit:** `main` @ `30733bd`
- **Alembic Head:** `0009_phase_j_engineering_intelligence (head)`
- **Working Tree:** Preserved `M frontend/tsconfig.app.tsbuildinfo`, `?? backend/direct_uvicorn_test.py`, `?? docs/phase-k-l-m-baseline-audit.md`, `?? docs/phase-k-final-verification-report.md`.
- **Test Baseline (Checkpoint 2):** Backend `143 passed, 2 skipped, 0 failed, 1 warning`; Frontend `5 passed, 0 failed` + `tsc -b && vite build` passed.

## 3. Frontend API Connectivity Audit
- **Base URL Resolution (`frontend/src/services/apiUtils.ts` + `api.ts`):**
  - `resolveApiBaseUrl(rawEnvUrl, isProd)` strips trailing slashes and appends `/api/v1` only if absent (preventing `/api/v1/api/v1`).
  - Only `apiUtils.ts:31` references `127.0.0.1:8000`, strictly gated by `!isProd`.
- **Multipart & JSON Requests:** `documentService.ts` uses `FormData` without manually setting a multipart `Content-Type` boundary, attaches `Authorization: Bearer <token>`, and preserves `mapVolumeTypeToBackendDocumentType()` (`main_report` -> `report`, `survey_investigation`/`annexure` -> `other`).
- **HTML-to-JSON Protection:** `looksLikeHtmlPayload()`, `parseJsonResponse()`, and `parseErrorResponse()` reject `text/html` / `<!doctype` / `<html` before `JSON.parse`, throwing `ApiHttpError(..., 'invalid_response')`.

## 4. Authentication & Session Audit
- `authService.ts` calls `POST /api/v1/auth/login` and `GET /api/v1/auth/me`, storing the JWT in `sessionStorage` (`dpr_access_token`).
- `DprSessionContext.tsx` restores `/auth/me` on mount when a token exists, clears tokens on `401` or `signOut()`, and exposes `apiStatusState` (`checking`, `healthy`, `unauthorized`, `not_ready`, `invalid_response`, `server_error`, `unreachable`) so `401` is never misclassified as `API Offline`.

## 5. CORS & Environment Audit
- Backend `Settings` (`backend/app/core/config.py`) parses comma-separated `CORS_ORIGINS`, rejects `*` in production, and allows `GET, POST, PATCH, DELETE, OPTIONS` with `allow_credentials=False` and `expose_headers=["Content-Disposition"]`.
- `python -m app.core.config_check` validates settings with all secrets masked (`<unset>` / `***`).
- Frontend `frontend/.env.example` documents `VITE_API_BASE_URL=https://dpr-intelligence-api.onrender.com/api/v1` for Vercel Production.

## 6. Render Health & Readiness Investigation
- **Local FastAPI OpenAPI (`30733bd`):** `81` paths — `/api/v1/health` (`True`), `/api/v1/health/ready` (`True`), `/api/v1/health/live` (`True`), `/api/v1/admin/diagnostics` (`True`).
- **Live Render OpenAPI (`https://dpr-intelligence-api.onrender.com/openapi.json`):** `78` paths — `/api/v1/health` (`True`), `/api/v1/projects/{project_id}/risks` (`True`), `/api/v1/health/ready` (`False`), `/api/v1/health/live` (`False`), `/api/v1/admin/diagnostics` (`False`).
- **Live Probes (2026-12-05T15:04:59Z):** `GET /api/v1/health` -> `200 OK`; `GET /api/v1/health/ready` -> `404`.
- **Confirmed Root Cause:** Render is currently serving the Phase J deployment (`78` paths, prior to Phase K commit `1c16858` which added the `3` observability/readiness routes).

## 7. Remaining Limitations & External Action Plan
1. Trigger Render manual redeploy from `main` (`30733bd`) + `alembic upgrade head`.
2. Confirm `VITE_API_BASE_URL=https://dpr-intelligence-api.onrender.com/api/v1` in Vercel Production env and trigger Vercel Production Redeploy.
3. Verify live authenticated browser workflow after redeploys.
4. Proceed to **Checkpoint 4 — Production Integration Audit**.
