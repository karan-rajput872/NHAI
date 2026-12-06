# Authentication Production Root-Cause Report

**Date:** 2026-12-06  
**Repository:** `https://github.com/karan-rajput872/NHAI` (`main @ 827c0b4`)  
**Frontend Origin (Screenshot):** `https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app`  
**Secondary Vercel Alias:** `https://highwayauthority.vercel.app`  
**Backend API Base:** `https://dpr-intelligence-api.onrender.com/api/v1`

---

## 1. Exact Observed Errors
1. **Login Page Error A (Red Banner):**
   `Cross-origin (CORS) request was blocked by the backend API. Ensure CORS_ORIGINS on the backend includes this frontend origin.`
2. **Login Page Error B (Google Sign-In Box):**
   `Google Sign-In requires VITE_GOOGLE_CLIENT_ID to be configured.`

---

## 2. Live Network & Endpoint Evidence (2026-12-06)

| Probe | Origin Header | Status | `Access-Control-Allow-Origin` | Observed Body / Finding |
|---|---|---|---|---|
| `GET /openapi.json` | — | `200 OK` | — | **78 paths** (local has **97 paths**). `/api/v1/auth/google` = `False`, `/api/v1/auth/refresh` = `False` |
| `GET /api/v1/health` | `https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app` | `200 OK` | `https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app` | `{"status":"ok","database":"ok",...,"environment":"production"}` |
| `GET /api/v1/health/live` | — | `404 Not Found` | — | `{"detail":"Not Found"}` |
| `OPTIONS /api/v1/auth/login` | `https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app` | `200 OK` | `https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app` | `OK` |
| `OPTIONS /api/v1/auth/login` | `https://highwayauthority.vercel.app` | `400 Bad Request` | *(omitted)* | `Disallowed CORS origin` |
| `OPTIONS /api/v1/auth/google` | `https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app` | `200 OK` | `https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app` | `OK` |
| `POST /api/v1/auth/login` (valid JSON) | `https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app` | **`500 Internal Server Error`** | ***(omitted)*** | `Internal Server Error` (plain text from Starlette `ServerErrorMiddleware`) |
| `POST /api/v1/auth/google` | `https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app` | `404 Not Found` | `https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app` | `{"detail":"Not Found"}` |
| `POST /api/v1/auth/guest` | `https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app` | `404 Not Found` | `https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app` | `{"detail":"Not Found"}` |

---

## 3. Root Causes

### Root Cause 1 — Unhandled `500 Internal Server Error` Drops CORS Headers (Misreported as CORS)
- `POST /api/v1/auth/login` on the live Render backend returned **`500 Internal Server Error`** (plain text `"Internal Server Error"`) **without** an `Access-Control-Allow-Origin` header.
- In FastAPI/Starlette, `CORSMiddleware` sits *inside* Starlette's `ServerErrorMiddleware`. When an unhandled exception escapes `ExceptionMiddleware` (or occurs in an inner middleware/route before FastAPI's JSON exception handler), `ServerErrorMiddleware` returns `500` **without CORS headers**.
- Because the browser blocks any cross-origin response lacking `Access-Control-Allow-Origin`, `fetch()` throws `TypeError`. `frontend/src/services/apiUtils.ts` (`classifyNetworkOrCorsError`) then probes `GET /api/v1/health` with `mode: 'no-cors'`, which succeeds (`200 OK`), causing the UI to display the CORS error banner instead of an HTTP 500 error.

### Root Cause 2 — Render Backend Is Stale (78 Paths vs 97 Local Paths)
- Render is still serving an older 78-path build (missing `/api/v1/auth/register`, `/api/v1/auth/google`, `/api/v1/auth/refresh`, `/api/v1/auth/guest`, `/api/v1/health/live`, `/api/v1/health/ready`, and Alembic migration `0010_phase_n_full_authentication`).
- Vercel already auto-deployed the new frontend (`827c0b4`), creating a frontend/backend deployment mismatch.

### Root Cause 3 — Secondary Vercel Origin Not in Render `CORS_ORIGINS`
- Render's `CORS_ORIGINS` allows `https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app`, but rejects `https://highwayauthority.vercel.app` with `400 Bad Request: Disallowed CORS origin`.

### Root Cause 4 — `VITE_GOOGLE_CLIENT_ID` Not Set in Vercel Build Environment
- `frontend/src/components/auth/GoogleSignInButton.tsx` reads `import.meta.env.VITE_GOOGLE_CLIENT_ID`. Because `VITE_GOOGLE_CLIENT_ID` is unset in Vercel, the compiled bundle shows `Google Sign-In requires VITE_GOOGLE_CLIENT_ID to be configured.`

---

## 4. Required Repairs
1. **Local Code Hardening (before next Render deploy):**
   - Harden `backend/app/main.py` so unhandled exceptions (both in `_unhandled_exception_handler` and an outer CORS-aware error guard) **always** emit `Access-Control-Allow-Origin` and `Vary: Origin` for approved origins so a `500` never masquerades as a CORS failure.
   - Harden `backend/app/core/config.py` (`cors_origin_list` + validation) to deduplicate origins, strip whitespace/trailing slashes, and reject invalid origin entries containing paths/queries/wildcards in production.
   - Add automated tests for CORS error-header preservation on `500` responses, origin normalization/validation, and disallowed-origin rejection.
2. **External Production Actions (Require User Approval & Dashboard Access):**
   - Deploy backend commit to Render and run Alembic migration `0010_phase_n_full_authentication`.
   - Set Render `CORS_ORIGINS` to include all approved frontend origins (e.g., `https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app,https://highwayauthority.vercel.app`).
   - Configure Google Cloud OAuth 2.0 Web Client ID, set `GOOGLE_OAUTH_CLIENT_ID` on Render and `VITE_GOOGLE_CLIENT_ID` on Vercel, and trigger a new Vercel build.
