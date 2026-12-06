# Authentication CORS Root-Cause & Repair Report

## 1. Root Causes Identified
1. **Unhandled `500 Internal Server Error` Dropped CORS Headers on Live Render:** `POST /api/v1/auth/login` on `https://dpr-intelligence-api.onrender.com/api/v1/auth/login` returned `HTTP 500 Internal Server Error` without `Access-Control-Allow-Origin`, causing the browser to reject the response as a CORS error and `apiUtils.ts` (`classifyNetworkOrCorsError`) to misreport it as a `CORS_ORIGINS` failure after `GET /api/v1/health` succeeded (`200 OK`).
2. **Stale Render Deployment:** Live `GET /openapi.json` has `78` paths (`Has /api/v1/auth/google: False`, `Has /api/v1/auth/refresh: False`, `POST /api/v1/auth/guest` -> `404`), whereas local `main @ 827c0b4` has `97` paths.
3. **Missing Secondary Vercel Alias in Render `CORS_ORIGINS`:** `OPTIONS /api/v1/auth/login` with `Origin: https://highwayauthority.vercel.app` returned `400 Bad Request: Disallowed CORS origin`.

## 2. Repairs Implemented Locally
- [config.py](file:///c:/Users/KIIT/OneDrive/Documents/DPR-Intelligence/backend/app/core/config.py): Deduplicated `cors_origin_list`, preserved whitespace/trailing-slash normalization, and added scheme/host-only validation (rejects paths/queries/fragments in `CORS_ORIGINS`).
- [main.py](file:///c:/Users/KIIT/OneDrive/Documents/DPR-Intelligence/backend/app/main.py): Added `_cors_headers_for_request()` so `_unhandled_exception_handler` (`500`) always emits `Access-Control-Allow-Origin`, `Access-Control-Expose-Headers: Content-Disposition`, and `Vary: Origin` for approved origins.
- [test_full_authentication.py](file:///c:/Users/KIIT/OneDrive/Documents/DPR-Intelligence/backend/tests/test_full_authentication.py): Added `test_cors_origin_normalization_preflight_and_error_headers`.

## 3. Required Render `CORS_ORIGINS` Value
Set on Render (comma-separated, no paths, no `*`):
```text
https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app,https://highwayauthority.vercel.app
```
