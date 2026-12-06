# DPR SENTRY — Complete Regression Report
- **Backend (`backend\.venv\Scripts\python.exe -m pytest -v -rs`):** `151 passed, 2 skipped, 0 failed, 1 warning in 123.66s` (skipped: `test_ocr.py:336` missing Tesseract binary; `test_phase_e_postgres_integration.py:40` unset `TEST_POSTGRES_URL`).
- **Frontend Unit Tests (`node --experimental-strip-types --test tests/apiUtils.test.mjs`):** `7 passed, 0 failed, 0 skipped`.
- **Frontend Production Build (`npm run build`):** Exit `0`, `1695 modules transformed`, `dist/assets/index-BUQ0OCAq.js 429.49 kB`, `0` errors (`12.18s`).
