# Phase K — Deployment Runbook

## 1. Backend (Render / Container Host)
1. Provision a managed PostgreSQL instance and a persistent disk (e.g. `/var/data/dpr-uploads`).
2. Set required environment variables in the host dashboard (never commit secrets):
   - `APP_ENV=production`
   - `JWT_SECRET_KEY=<random >=32-char secret>`
   - `CORS_ORIGINS=https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app`
   - `DATABASE_URL=postgresql+psycopg://USER:PASS@HOST:5432/DB?sslmode=require`
   - `REQUIRE_POSTGRES_IN_PRODUCTION=true`
   - `UPLOAD_STORAGE_DIR=/var/data/dpr-uploads`
   - `TRUST_PROXY_HEADERS=true`
3. Run pre-flight config check: `python -m app.core.config_check` (must exit `0` with `"valid": true`).
4. Run database migrations: `alembic upgrade head` (expected head: `0009_phase_j_engineering_intelligence`).
5. Start API: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
6. Verify probes:
   - `GET /api/v1/health/live` -> `200` `{"status": "alive", ...}`
   - `GET /api/v1/health/ready` -> `200` `{"status": "ready", ...}`

## 2. Frontend (Vercel)
1. In Vercel Project Settings -> Environment Variables, set:
   - `VITE_API_BASE_URL=https://dpr-intelligence-api.onrender.com/api/v1`
2. Trigger a **redeploy** (Vite bakes `VITE_*` variables at build time; setting the env var without rebuilding will leave the old bundle pointing to `/api/v1`!).
3. Confirm `Topbar` shows `API 0.2.0` (green) and `/login` authenticates against `POST /api/v1/auth/login`.
