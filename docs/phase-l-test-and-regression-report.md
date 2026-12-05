# Phase L — Test & Regression Report

## 1. Backend Verification
- **Configuration Check (`cd backend; .\.venv\Scripts\python.exe -m app.core.config_check`):** Exit `0`, `"valid": true`, `0` errors.
- **Alembic Head (`cd backend; .\.venv\Scripts\alembic.exe heads`):** `0009_phase_j_engineering_intelligence (head)`.
- **Full Backend Regression (`cd backend; .\.venv\Scripts\python.exe -m pytest -v -rs`):**
  - **142 passed, 2 skipped, 0 failed, 1 warning** (67.20s).
  - **Skipped:** `tests/test_ocr.py:324` (Tesseract binary unavailable), `tests/test_phase_e_postgres_integration.py:40` (`TEST_POSTGRES_URL` unavailable).

## 2. Frontend Verification
- **Unit Tests (`cd frontend; node --experimental-strip-types --test tests/apiUtils.test.mjs`):**
  - **5 passed, 0 failed** (459ms).
- **TypeScript & Production Build (`cd frontend; npm run build` -> `tsc -b && vite build`):**
  - **Passed, 0 errors** (`dist/assets/index-CSx3nRAs.js 371.97 kB`, 8.48s).

## 3. Live Deployment Probes
- **Render Health (`GET https://dpr-intelligence-api.onrender.com/api/v1/health`):** `200 OK` (`{"status":"ok","database":"ok","environment":"production"}`).
- **Render Readiness (`GET https://dpr-intelligence-api.onrender.com/api/v1/health/ready`):** `404` on currently live Render deployment (confirming Render has not yet been redeployed with the latest Phase K/L changes).
- **Vercel (`https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app/dashboard`):** Protected by Vercel Deployment Protection (604 KB auth HTML returned to unauthenticated `Invoke-WebRequest`), and needs redeploy after pushing Phase L fixes.
