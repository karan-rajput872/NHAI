# Phase K — Implementation Report

**Status:** PHASE K ACCEPTED WITH DOCUMENTED LIMITATIONS

## 1. Summary of Implemented Changes (K1–K12)

### Backend Infrastructure, Security & Reliability
- `backend/app/core/config.py` & `backend/app/core/config_check.py`: Added `require_postgres_in_production`, `ai_provider_enabled`, `ai_provider_name`, `ai_api_key`, `rate_limit_auth_per_minute`, `trust_proxy_headers`, `log_level`; added non-mutating `python -m app.core.config_check` CLI with secret masking.
- `backend/app/core/db_backup.py`: Safe SQLite online backup (`create_sqlite_backup`) and SHA-256 + `alembic_version` verified restore (`restore_sqlite_backup`), plus `UnsupportedDatabaseBackupError` with `pg_dump`/`pg_restore` instructions for PostgreSQL.
- `backend/app/services/storage_journal.py`: Durable pre-operation quarantine journal (`INTENT_QUARANTINE`), idempotent restart recovery (`recover_pending_journal_entries` skipping malformed/incomplete entries safely), and `.locks/*.lock` cross-process lock markers.
- `backend/app/core/rate_limit.py` & `backend/app/api/routes/auth.py`: Process-local `SlidingWindowRateLimiter` on `POST /api/v1/auth/login` (`429 Too Many Requests`, proxy-header safe by default).
- `backend/app/core/observability.py` & `backend/app/main.py`: `RequestCorrelationMiddleware` (`X-Request-ID` validation/generation + secret-free structured JSON access logs) and global `@application.exception_handler(Exception)` returning safe `500` JSON with `request_id` (no raw stack traces or secret leakage).
- `backend/app/api/routes/health.py`: Separated `/api/v1/health`, `/api/v1/health/live`, `/api/v1/health/ready`, and ADMIN-only `/api/v1/admin/diagnostics`, explicitly reporting `persistent_storage_configured` and ephemeral/SQLite warnings.

### Frontend Production & API Contract Fixes (K10)
- `frontend/src/services/apiUtils.ts` & `frontend/src/services/api.ts`:
  - `resolveApiBaseUrl()` normalizes trailing slashes and `/api/v1` suffix cleanly.
  - `parseJsonResponse()` and `parseErrorResponse()` detect HTML (`<!doctype` / `text/html`) before `JSON.parse`, preventing raw `SyntaxError: Unexpected token '<'` on Vercel SPA rewrites or Render proxy HTML pages.
  - `classifyApiHealthState()` distinguishes `'checking'`, `'healthy'`, `'unauthorized'` (`401` != offline), `'not_ready'` (`503`), `'invalid_response'`, `'server_error'`, and `'unreachable'`.
- `frontend/src/context/DprSessionContext.tsx` & `frontend/src/components/layout/Topbar.tsx`: Exposed `apiStatusState` and accurate status labels (`API Online`, `API Auth Required`, `API Not Ready`, `API Invalid Response`, `API Server Error`, `API Offline`).
- `frontend/src/services/extractionService.ts`: Attached `buildAuthHeaders()` and `parseJsonResponse()`.
- `frontend/.env.example`: Documented `VITE_API_BASE_URL` for both local dev and Render production.

### CI & Docker
- `.github/workflows/ci.yml`: Backend pytest + Alembic head + frontend `npm ci` + `tsc -b && vite build`.
- `backend/Dockerfile` & `backend/.dockerignore`: Added `HEALTHCHECK` targeting `/api/v1/health/live` and excluded `.venv/`, `data/`, `.env`, `tests/`, and `direct_uvicorn_test.py`.
