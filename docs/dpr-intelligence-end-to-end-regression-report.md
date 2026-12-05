# DPR Intelligence — End-to-End Regression Report

## 1. Backend Regression (`.\.venv\Scripts\python.exe -m pytest -v -rs` in `backend/`)
- **Exit Code:** `0` | **Duration:** `109.62s` (`2m0s`)
- **Result:** **`146 passed, 2 skipped, 0 failed, 1 warning`** (`StarletteDeprecationWarning`)
- **Skipped (Environment-Dependent):**
  - `tests\test_ocr.py:336`: Real Tesseract binary unavailable locally.
  - `tests\test_phase_e_postgres_integration.py:40`: `TEST_POSTGRES_URL` not configured locally.
- **Guest E2E Coverage (`tests/test_guest_workspace.py`):** Verified `POST /api/v1/auth/guest`, `/auth/me`, project create/list, synthetic PDF upload/extraction, validation, risk assessment, executive summary, JSON/XLSX/PDF exports, two-guest isolation (`403`), admin `403`, and unauthenticated `401`.

## 2. Frontend Tests & Production Build (`frontend/`)
- **API Utility Tests (`node --experimental-strip-types --test tests/apiUtils.test.mjs`):** Exit `0` | **`7 passed, 0 failed`** (`700.70ms`).
- **Production Build (`npm run build` / `tsc -b && vite build`):** Exit `0` | **`11.06s`**, `1688` modules transformed, `dist/assets/index-BzvD0X0y.js 372.30 kB`, `0` errors.

## 3. Limitations
- Live Vercel-to-Render authenticated browser E2E remains `BLOCKED` until Render and Vercel are redeployed with user approval.
