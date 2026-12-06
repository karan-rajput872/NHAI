# DPR SENTRY — Complete Issue Register

| Issue ID | Module | Observed Symptom | Root Cause | Severity | Status |
|---|---|---|---|---|---|
| `ISS-01` | Registration | `Not Found` (`404`) | Render backend still at `78` OpenAPI paths (`/api/v1/auth/register` missing on Render; present locally in `97` paths) | Critical | `VERIFIED` locally / `BLOCKED` on Render deploy |
| `ISS-02` | Login / CORS | CORS blocked banner on `POST /auth/login` | Live Render `POST /api/v1/auth/login` returned `500` without `Access-Control-Allow-Origin`; `highwayauthority.vercel.app` also rejected (`400`) | Critical | `VERIFIED` locally (`aba7284` adds CORS headers to `500`) / `BLOCKED` on Render |
| `ISS-03` | Google Sign-In | `Google Sign-In requires VITE_GOOGLE_CLIENT_ID` | `VITE_GOOGLE_CLIENT_ID` unset in Vercel; `GOOGLE_OAUTH_CLIENT_ID` unset on Render | High | `BLOCKED` pending Google Cloud + Vercel/Render env |
| `ISS-04` | Guest / Projects / Upload / Risk | `404` or `Authentication credentials were not provided` | Live Render lacks `/api/v1/auth/guest` (`404`) and Phase N auth/session endpoints | Critical | `VERIFIED` locally / `BLOCKED` on Render deploy |
| `ISS-05` | Extraction Explorer | `Structured Extraction Not Yet Implemented` | Frontend `EXTRACTION_API_AVAILABLE = true`; banner triggered by `404` (`PendingBackendEndpointError`) from stale `78`-path Render | High | `VERIFIED` locally / `BLOCKED` on Render deploy |
| `ISS-06` | Cross-Document Comparison | Missing comparison data | Backend `/projects/{id}/validations` & `/validate` implemented locally; blocked on stale Render | High | `VERIFIED` locally / `BLOCKED` on Render deploy |
| `ISS-07` | Admin Diagnostics & Health | `404` on `/admin/diagnostics`, `/health/live`, `/health/ready` | Present in local `97`-path OpenAPI, missing on `78`-path Render | Medium | `VERIFIED` locally / `BLOCKED` on Render deploy |
| `ISS-08` | Storage / DB Backup / OCR | Unverified disk, SQLite-only `db_backup.py`, no Tesseract in Dockerfile | No `render.yaml`; `db_backup.py` requires `pg_dump` for Postgres; `Dockerfile` lacks `tesseract-ocr` | High | `BLOCKED` / Documented limitation |
