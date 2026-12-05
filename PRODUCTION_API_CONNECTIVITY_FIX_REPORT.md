
# DPR SENTRY — URGENT FIX 1: PRODUCTION BACKEND API CONNECTIVITY REPORT

**Project:** DPR SENTRY (NHAI Innovation Hackathon 8.0)  
**Date:** 2026-12-05  
**Scope:** Diagnose and fix the production `"Backend API is unreachable — Received HTML instead of JSON from the API. Verify VITE_API_BASE_URL points to the backend API."` error, verify the deployed Render backend, improve frontend API configuration and failure classification, verify CORS, and test local + production endpoints.

---

## 1. Root cause

1. **Missing build-time `VITE_API_BASE_URL` on Vercel + relative `/api/v1` fallback:**
   - Live inspection of the deployed Vercel frontend (`https://highwayauthority.vercel.app`, asset `/assets/index-CSx3nRAs.js`) confirmed that `import.meta.env.VITE_API_BASE_URL` was baked in as an empty string (`""`) at build time.
   - `resolveApiBaseUrl("", true)` in `frontend/src/services/apiUtils.ts` fell back to the relative path `"/api/v1"` when `import.meta.env.PROD === true`.
   - `frontend/vercel.json` contained a catch-all rewrite (`"source": "/(.*)" -> "/index.html"`), so requesting `/api/v1/health` on the Vercel host returned the React SPA `index.html` instead of JSON.
2. **Misleading alert title in `NotificationArea.tsx`:**
   - While `Topbar.tsx` already used `apiStatusState` (`invalid_response`, `unauthorized`, `not_ready`, etc.), `frontend/src/components/layout/NotificationArea.tsx` still hardcoded `"Backend API is unreachable"` for every `backendOnline === false` failure, producing the combined banner:
     `"Backend API is unreachable — Received HTML instead of JSON from the API. Verify VITE_API_BASE_URL points to the backend API."`
3. **Production CORS mismatch on the deployed Render backend:**
   - Live preflight probes against the deployed FastAPI backend (`https://dpr-intelligence-api.onrender.com`, documented in `docs/phase-l-deployment-runbook.md` and `frontend/.env.example`) revealed that Render's `CORS_ORIGINS` currently allows `https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app` (`HTTP 200`) but **rejects** the primary production domain `https://highwayauthority.vercel.app` (`HTTP 400 Disallowed CORS origin`).

---

## 2. Actual requested URL

- **Production frontend (current live Vercel bundle `index-CSx3nRAs.js`):**
  - `API_BASE_URL` resolved to `"/api/v1"` (same-origin on Vercel).
  - Health probe requested: `GET https://highwayauthority.vercel.app/api/v1/health`
- **Verified deployed FastAPI backend (from `docs/phase-l-deployment-runbook.md` & `frontend/.env.example`):**
  - Base URL: `https://dpr-intelligence-api.onrender.com/api/v1`
  - `/api/v1/health`, `/openapi.json`, and `/api/v1/documents/process` are all present in the backend OpenAPI schema (78 paths total).

---

## 3. Actual response status and content type

| Target | Request | HTTP Status | Content-Type | Origin / Body Observed |
|---|---|---|---|---|
| Live Vercel Frontend | `GET https://highwayauthority.vercel.app/api/v1/health` | `200` | `text/html; charset=utf-8` | `Server: Vercel`; returned SPA `index.html` (`<!doctype html>...DPR SENTRY...`) |
| Live Render Backend | `GET https://dpr-intelligence-api.onrender.com/api/v1/health` | `200` | `application/json` | FastAPI: `{"status":"ok","database":"ok","service":"DPR Intelligence API","version":"0.2.0","environment":"production",...}` |
| Live Render Backend | `GET https://dpr-intelligence-api.onrender.com/openapi.json` | `200` | `application/json` | FastAPI OpenAPI `3.1.0` schema (`78` paths) |
| Live Render Backend | `POST https://dpr-intelligence-api.onrender.com/api/v1/documents/process` (unauthenticated) | `401` | `application/json` | FastAPI: `{"detail":"Authentication credentials were not provided."}` |

---

## 4. Corrected files

*(Note: Local branch `frontend` was first merged with `origin/main` `d07329e` so all Phase F–L endpoints, auth, and `apiUtils.ts` were aligned while preserving B2.1 lazy report renderers and CI workflows.)*

### Frontend
- `frontend/.env.production` *(created)* — Sets production default `VITE_API_BASE_URL=https://dpr-intelligence-api.onrender.com/api/v1` and `VITE_MAX_UPLOAD_SIZE_MB=25` for Vite production builds while preserving `frontend/.env.example` (`http://127.0.0.1:8000/api/v1`) for local development.
- `frontend/vercel.json` — Restricted SPA rewrite to `"/((?!api/).*)"` -> `"/index.html"` so `/api/*` paths on Vercel never silently return `200 text/html`.
- `frontend/src/services/apiUtils.ts` —
  - `resolveApiBaseUrl`: normalizes trailing slashes, avoids duplicate `/api/v1`, preserves localhost only in dev (`isProd=false`), and stops silently falling back to relative `"/api/v1"` in production when unset.
  - Added `detectApiConfigurationError` to reject empty, relative, invalid, or self-origin (`window.location.origin`) API URLs before sending requests.
  - Added `cors_error` and `unconfigured` to `ApiErrorKind` and `ApiHealthState`, mapped HTTP `502`/`503`/`504` to `not_ready`, and added `classifyNetworkOrCorsError` (using a lightweight cross-origin `no-cors` reachability check to distinguish CORS rejection from network outage).
- `frontend/src/services/api.ts` — Integrated `detectApiConfigurationError` and `classifyNetworkOrCorsError` into `requestJson` and `requestBlob`.
- `frontend/src/services/documentService.ts` — Added preflight config check, CORS vs. network classification in `xhr.onerror`, HTML payload rejection on non-2xx XHR responses, `401` token cleanup, and reused `requestJson` across helper functions while preserving `POST /api/v1/documents/process`.
- `frontend/src/services/projectService.ts` & `frontend/src/services/extractionService.ts` — Delegated to `requestJson` to share unified error classification and configuration guards.
- `frontend/src/components/layout/NotificationArea.tsx` & `frontend/src/components/layout/Topbar.tsx` — Replaced the single hardcoded `"Backend API is unreachable"` title with `apiStatusState`-specific titles (`Invalid API response`, `Cross-origin (CORS) request blocked`, `API base URL not configured`, `Backend service temporarily unavailable`, `Backend API server error`, `Network error: backend API unreachable`) and matching Topbar status badges.
- `frontend/tests/apiUtils.test.mjs` — Updated and expanded unit tests (`7/7` passing) covering production URL validation, self-origin detection, HTML rejection without raw HTML leakage, CORS vs. network distinction, and `502`/`503`/`504` classification.

### Backend & Runbook
- `backend/app/core/config.py` & `backend/app/main.py` — Normalized trailing slashes in `cors_origin_list`, added optional `CORS_ORIGIN_REGEX` (with production wildcard guard `.*` / `^.*$` rejected), and wired `allow_origin_regex` into `CORSMiddleware` without relaxing explicit origin enforcement.
- `backend/.env.example` & `docs/phase-l-deployment-runbook.md` — Documented both `https://highwayauthority.vercel.app` and `https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app` in `CORS_ORIGINS`.
- `backend/tests/test_production_readiness.py` — Added `test_cors_normalizes_trailing_slashes_and_permits_vercel_production_origin`.

---

## 5. CORS status

- **Local FastAPI backend (`127.0.0.1:8000`) against local Vite dev (`127.0.0.1:5173`):**
  - `OPTIONS /api/v1/documents/process` (`Origin: http://127.0.0.1:5173`) -> `200`, `Access-Control-Allow-Origin: http://127.0.0.1:5173`.
  - `GET /api/v1/health` (`Origin: http://127.0.0.1:5173`) -> `200 application/json`, `Access-Control-Allow-Origin: http://127.0.0.1:5173`.
- **Deployed Render backend (`https://dpr-intelligence-api.onrender.com`):**
  - `OPTIONS /api/v1/health` (`Origin: https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app`) -> `200 text/plain; charset=utf-8`, `Access-Control-Allow-Origin: https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app`.
  - `OPTIONS /api/v1/health` (`Origin: https://highwayauthority.vercel.app`) -> **`400 text/plain; charset=utf-8` (`Disallowed CORS origin`)**, `Access-Control-Allow-Origin: None`.
  - **Action required on Render:** Update Render's `CORS_ORIGINS` environment variable for `dpr-intelligence-api` to include `https://highwayauthority.vercel.app` (exact string: `https://highwayauthority.vercel.app,https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app`).

---

## 6. Local verification

All local checks passed after the final code changes:

- **Frontend unit tests (`node --experimental-strip-types --test tests/apiUtils.test.mjs`):** `7 passed, 0 failed`.
- **Frontend TypeScript check (`npm run typecheck`):** Passed (`exit 0`).
- **Frontend production build (`npm run build`):** Passed (`exit 0`, `1689` modules in `10.57s`); verified `https://dpr-intelligence-api.onrender.com/api/v1` is baked into `frontend/dist/assets/index-BEZ2zyya.js`.
- **Backend compile & dependency checks:** `compileall -q app tests` (`exit 0`), `pip check` (`No broken requirements found.`), `python -B -m app.core.config_check` (`valid: true`).
- **Backend pytest suite (`.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider -v`):** **`144 passed, 2 skipped, 1 warning in 71.39s`** (`146` collected; host skips: Tesseract binary and `TEST_POSTGRES_URL`).
- **Live local frontend (`127.0.0.1:5173`) + local backend (`127.0.0.1:8000`):**
  - `GET http://127.0.0.1:5173/` -> `200 text/html`
  - `GET http://127.0.0.1:8000/api/v1/health` -> `200 application/json` (`status: ok`, `database: ok`)
  - `GET http://127.0.0.1:8000/openapi.json` -> `200 application/json`
  - `OPTIONS http://127.0.0.1:8000/api/v1/documents/process` -> `200`, `ACAO: http://127.0.0.1:5173`
  - `POST http://127.0.0.1:8000/api/v1/documents/process` (unauthenticated) -> `401 application/json`, `ACAO: http://127.0.0.1:5173` (authenticated `200` processing verified in `tests/test_api.py` and `tests/test_p0_hardening.py`).

---

## 7. Production verification

- **Deployed Render Backend (`https://dpr-intelligence-api.onrender.com`):** Verified live (`GET /api/v1/health` -> `200 application/json`; `GET /openapi.json` -> `200 application/json`, 78 paths; `POST /api/v1/documents/process` unauthenticated -> `401 application/json`).
- **Deployed Vercel Frontend (`https://highwayauthority.vercel.app`):** **Not yet updated on Vercel.** Because these repository fixes are still local (unpushed) and Render's `CORS_ORIGINS` does not yet list `https://highwayauthority.vercel.app`, the live Vercel deployment still serves the pre-fix bundle requesting `/api/v1/health` on the Vercel host (`200 text/html`). **Production is therefore NOT claimed as fixed until the hosting actions below are completed and re-verified.**

---

## 8. Remaining hosting dependencies

1. **Commit & Push Changes:** Complete/commit the `origin/main` merge + Urgent Fix 1 changes on GitHub (`main` / `frontend`).
2. **Update Render Environment Variable (`dpr-intelligence-api`):**
   - Set `CORS_ORIGINS=https://highwayauthority.vercel.app,https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app` in Render Dashboard and let Render redeploy/restart.
   - Verify `OPTIONS https://dpr-intelligence-api.onrender.com/api/v1/health` with `Origin: https://highwayauthority.vercel.app` returns `200` and `Access-Control-Allow-Origin: https://highwayauthority.vercel.app`.
3. **Redeploy Vercel Frontend (`highwayauthority`):**
   - Set `VITE_API_BASE_URL=https://dpr-intelligence-api.onrender.com/api/v1` in Vercel Project Settings -> Environment Variables (matching `frontend/.env.production`) and trigger a Production Redeploy.
   - Verify in browser on `https://highwayauthority.vercel.app` that `/api/v1/health` is requested against `https://dpr-intelligence-api.onrender.com/api/v1/health` and returns `200 application/json` (Topbar displays `API 0.2.0` green).
