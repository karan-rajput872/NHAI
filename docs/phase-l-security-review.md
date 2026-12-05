# Phase L — Security Review

## 1. Authentication & Authorization
- JWT HS256 signing/verification (`JWT_SECRET_KEY` >= 32 chars enforced in production), password hashing, and RBAC (`ADMIN`, `ENGINEER`, `REVIEWER`, `VIEWER`) remain intact and unweakened.
- Protected project/document/risk endpoints return `401` when unauthenticated and `403` on cross-project/role violations.
- Frontend stores JWT in `sessionStorage`, attaches `Authorization: Bearer <token>` across `api.ts`, `projectService.ts`, `documentService.ts`, `extractionService.ts`, and `riskService.ts`, restores `/auth/me` on refresh, and clears tokens on `401`.

## 2. Rate Limiting & Proxy Safety
- `POST /api/v1/auth/login` enforces `SlidingWindowRateLimiter` (`RATE_LIMIT_AUTH_PER_MINUTE=30`, returning `429`).
- **Process-Local Limitation:** Rate limiting and `threading.Lock` are process-local per worker; multi-worker deployments behind Render/reverse proxy should pair with proxy-level rate limiting (`TRUST_PROXY_HEADERS=true`).

## 3. Error Handling & Secret Protection
- Global `@application.exception_handler(Exception)` in `backend/app/main.py` returns `{"detail": "Internal server error.", "request_id": "..."}` (`500`) without exposing tracebacks, DB URLs, or secrets.
- `python -m app.core.config_check` masks all secret values (`***` / `<unset>`).
- Frontend `parseJsonResponse()` rejects HTML responses cleanly without leaking tokens.
