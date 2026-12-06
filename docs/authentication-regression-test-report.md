# Authentication Regression Test Report

**Date:** 2026-12-06  
**Branch / Base Commit:** `main @ 827c0b4` + uncommitted CORS & error-header hardening

## 1. Backend Full Suite (`backend/`)
- **Command:** `.\.venv\Scripts\python.exe -m pytest -v -rs`
- **Result:** **`151 passed, 2 skipped, 0 failed, 1 warning in 123.66s (0:02:03)`**
- **Skipped Cases:**
  - `tests\test_ocr.py:336` — Real Tesseract binary not installed on PATH.
  - `tests\test_phase_e_postgres_integration.py:40` — `TEST_POSTGRES_URL` not configured locally.
- **Auth & CORS Tests (`tests/test_full_authentication.py`, 4/4 passed):**
  - `test_registration_login_remember_me_rotation_and_reuse_detection`
  - `test_google_oidc_registration_linking_and_unlink_guard` (mocked Google ID token verification)
  - `test_password_reset_email_verification_and_cross_user_isolation`
  - `test_cors_origin_normalization_preflight_and_error_headers`

## 2. Frontend Tests & Production Build (`frontend/`)
- **Unit Tests:** `node --experimental-strip-types --test tests/apiUtils.test.mjs` -> **`7 passed, 0 failed, 0 skipped`**
- **Production Build:** `npm run build` (`tsc -b && vite build`) -> **Exit 0** (`1695 modules transformed`, `dist/assets/index-BUQ0OCAq.js 429.49 kB`, `0` errors, `12.18s`).
