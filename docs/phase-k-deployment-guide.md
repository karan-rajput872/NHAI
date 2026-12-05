# Phase K — Deployment Guide

## 1. Mandatory Production Environment Variables
| Variable | Required in Prod | Safe Example / Notes |
|---|---|---|
| `APP_ENV` | Yes | `production` |
| `JWT_SECRET_KEY` | Yes | Random >= 32-char secret (never commit) |
| `CORS_ORIGINS` | Yes | `https://dpr.example.gov.in` (no `*`) |
| `DATABASE_URL` | Yes | `postgresql+psycopg://USER:PASS@HOST:5432/DB?sslmode=require` |
| `REQUIRE_POSTGRES_IN_PRODUCTION` | Recommended | `true` |
| `UPLOAD_STORAGE_DIR` | Yes | `/var/lib/dpr-intelligence/uploads` (persistent volume) |
| `RATE_LIMIT_AUTH_PER_MINUTE` | Optional | `30` |
| `TRUST_PROXY_HEADERS` | Optional | `true` only behind a trusted reverse proxy |
| `AI_PROVIDER_ENABLED` / `AI_API_KEY` | Optional | `false` (uses deterministic fallback) |
| `OCR_ENABLED` / `TESSERACT_CMD` | Optional | `true` / path to `tesseract` binary |

## 2. Pre-Startup & Migration Sequence
1. Validate config without mutating DB: `python -m app.core.config_check`
2. Take a pre-migration backup (`pg_dump` for PostgreSQL or `create_sqlite_backup` for SQLite).
3. Apply migrations: `alembic upgrade head` (expected head: `0009_phase_j_engineering_intelligence`).
4. Start API: `uvicorn app.main:app --host 0.0.0.0 --port 8000`
5. Verify probes: `GET /api/v1/health/live` (`200`) and `GET /api/v1/health/ready` (`200`).
6. Frontend: build `frontend/` with `VITE_API_BASE_URL=https://<api-host>/api/v1` and `npm run build`.
