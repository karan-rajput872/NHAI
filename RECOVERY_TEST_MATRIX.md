# DPR SENTRY — Recovery Test Matrix

| Test Name | Environment | Expected Result | Actual Result | Status |
|---|---|---|---|---|
| Backend Full Regression Suite | Local (`pytest`, SQLite) | Pass all non-external tests | `154 passed, 2 skipped, 0 failed` (`136.50s`) | `PASSED` |
| Frontend API Utility Tests | Local (`node --test`) | Pass all 7 tests | `7 passed, 0 failed, 0 skipped` | `PASSED` |
| Frontend Production Build | Local (`tsc -b && vite build`) | Exit 0, 0 TS errors | Exit 0 (`10.79s`, `431.31 kB`) | `PASSED` |
| Live Local 2-Doc NHAI E2E | Local `uvicorn` (`127.0.0.1:8012`) | Guest -> Upload -> Extract -> Validate -> Obs -> Risk -> 6 Exports | `14` entities, `17` validations, `5` obs, `6` exports `200 OK` | `PASSED` |
| Live Render `/api/v1/health` | Production Render | `200 OK` | `200 OK` (`database: ok`) | `PASSED` |
| Live Render `/api/v1/auth/guest` | Production Render | `200 OK` | `404 Not Found` (`78` paths on Render vs `98` local) | `BLOCKED` (Render deploy needed) |
| Real Tesseract OCR | Local | Scanned PDF OCR | Skipped (`Tesseract` not installed) | `SKIPPED` |
| Live PostgreSQL Integration | Local | Real Postgres checks | Skipped (`TEST_POSTGRES_URL` unset) | `SKIPPED` |
