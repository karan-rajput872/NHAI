# Phase K — Security Audit

## 1. Configuration & Secret Handling
- `Settings` rejects weak/placeholder `JWT_SECRET_KEY` (< 32 chars), wildcard `*` CORS, `REQUIRE_POSTGRES_IN_PRODUCTION=true` with SQLite, and `AI_PROVIDER_ENABLED=true` without `AI_API_KEY` when `APP_ENV=production`.
- `python -m app.core.config_check` masks all secrets (`***` / `<unset>`) and masks database passwords via `masked_database_url`.
- `RequestCorrelationMiddleware` logs only method, path, status code, duration, outcome, and validated `X-Request-ID` (`[A-Za-z0-9._-]{1,64}`), never logging credentials, JWTs, headers, or DPR payloads.

## 2. Rate Limiting & Endpoint Protection
- `POST /api/v1/auth/login` enforces `SlidingWindowRateLimiter` (`RATE_LIMIT_AUTH_PER_MINUTE`, default 30/min) returning `429 Too Many Requests` with `Retry-After`.
- Client IP resolution ignores `X-Forwarded-For` unless `TRUST_PROXY_HEADERS=true`.
- `GET /api/v1/admin/diagnostics` enforces `require_admin` (`401` unauthenticated, `403` non-ADMIN, `200` ADMIN).

## 3. Frontend Security
- No hardcoded `127.0.0.1` API URL in production builds (`import.meta.env.PROD` falls back to `/api/v1`).
- No backend secrets in `VITE_*` variables; JWT stored in `sessionStorage` and cleared on `401`.
- Consequential risk actions (re-assess, resolve) require explicit operator confirmation.
