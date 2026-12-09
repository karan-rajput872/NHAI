# End-to-End Test Report
- **Frontend Unit Tests (`tests/apiUtils.test.mjs`):** `7 passed, 0 failed, 0 skipped`.
- **Frontend Production Build (`tsc -b && vite build`):** Exit `0`, `1696 modules transformed`, `dist/assets/index-BTZPvLcb.js` / `index-B5ahwW72.js`, `0` errors.
- **Backend Migration Tests (`tests/test_phase_j_migrations.py`):** `3 passed, 0 failed`.
- **Backend Full Suite (`backend\.venv\Scripts\python.exe -m pytest -v -rs`):** **`155 passed, 2 skipped, 0 failed, 1 warning in 114.37s`** (skipped: `tests\test_ocr.py:336` Tesseract unavailable; `tests\test_phase_e_postgres_integration.py:40` `TEST_POSTGRES_URL` unset).
