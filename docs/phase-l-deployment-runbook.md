# Phase L — Deployment Runbook

## 1. Pre-Deployment Verification (Local)
1. Backend config check: `cd backend; python -m app.core.config_check`
2. Backend regression: `cd backend; pytest -v -rs`
3. Frontend tests & build: `cd frontend; node --experimental-strip-types --test tests/apiUtils.test.mjs; npm run build`

## 2. Render Backend Deployment Steps
1. Approve & push the Phase K+L commit to `main` on `https://github.com/karan-rajput872/NHAI`.
2. In Render Dashboard (`dpr-intelligence-api`):
   - Verify `APP_ENV=production`, `DB_AUTO_INIT=false`, `REQUIRE_POSTGRES_IN_PRODUCTION=true`, `TRUST_PROXY_HEADERS=true`.
   - Verify `CORS_ORIGINS` includes both `https://highwayauthority.vercel.app` and `https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app`.
   - Set `UPLOAD_STORAGE_DIR` to a mounted Persistent Disk path (if upgraded from Free tier) and `JWT_SECRET_KEY` (>= 32 chars).
   - Run `alembic upgrade head` against Render PostgreSQL (expected head: `0009_phase_j_engineering_intelligence`).
3. Verify live Render endpoints:
   - `GET https://dpr-intelligence-api.onrender.com/api/v1/health` -> `200`
   - `GET https://dpr-intelligence-api.onrender.com/api/v1/health/live` -> `200`
   - `GET https://dpr-intelligence-api.onrender.com/api/v1/health/ready` -> `200`

## 3. Vercel Frontend Deployment Steps
1. In Vercel Project Settings -> Environment Variables, confirm:
   - `VITE_API_BASE_URL=https://dpr-intelligence-api.onrender.com/api/v1`
2. Trigger a **Production Redeploy** on Vercel after pushing `main` so Vite bakes the updated API client and `VITE_API_BASE_URL` into the bundle.
3. Verify in browser:
   - Topbar shows `API 0.2.0` (green) or `API Auth Required` (amber) — never `Unexpected token '<'`.
   - Sign in on `/login`, create a project, upload a synthetic PDF, refresh the page, and confirm persistence.

## 4. Rollback Plan
- **Frontend:** Instant rollback to previous Vercel deployment in Vercel Deployments UI.
- **Backend:** Roll back Render deployment to previous commit (`d9ef79e` / `1c16858`); all Phase K/L changes are additive with no destructive schema changes.
