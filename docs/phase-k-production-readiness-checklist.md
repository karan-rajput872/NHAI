# Phase K — Production Readiness Checklist

| Item | Status | Notes |
|---|---|---|
| Production configuration validation (`config_check.py`) | VERIFIED COMPLETE | Rejects weak JWT, `*` CORS, missing AI key, or SQLite when `REQUIRE_POSTGRES_IN_PRODUCTION=true` |
| Alembic migration head (`0009_phase_j_engineering_intelligence`) | VERIFIED COMPLETE | Verified via `alembic heads` and migration tests |
| PostgreSQL live runtime & migration verification | BLOCKED | `TEST_POSTGRES_URL` unavailable on local host |
| Persistent document storage mounted on Render | IMPLEMENTED — EXTERNAL VERIFICATION REQUIRED | Code warns when `UPLOAD_STORAGE_DIR` is relative; Render persistent disk must be attached in dashboard |
| Quarantine journal & purge failure handling | VERIFIED COMPLETE | Tested interrupted, malformed, incomplete, and purge-failure paths |
| Authentication, RBAC & login rate limiting | VERIFIED COMPLETE | Process-local rate limiter (`SlidingWindowRateLimiter`); pair with proxy rate limit for multi-worker |
| Health, readiness & ADMIN diagnostics | VERIFIED COMPLETE | `/health`, `/health/live`, `/health/ready`, `/admin/diagnostics` tested |
| Structured logging & safe 500 error responses | VERIFIED COMPLETE | `RequestCorrelationMiddleware` + global exception handler tested |
| OCR (Tesseract) runtime availability | BLOCKED | Binary unavailable on host; graceful fallback verified |
| AI provider integration | IMPLEMENTED — EXTERNAL VERIFICATION REQUIRED | Optional hook disabled by default; deterministic fallback verified |
| Frontend API contract, HTML guard & Vercel build | VERIFIED COMPLETE | `4` Node unit tests + `tsc -b && vite build` pass; requires `VITE_API_BASE_URL` on Vercel |
| Docker image build (`docker build`) | BLOCKED | Docker CLI not installed on local host |
