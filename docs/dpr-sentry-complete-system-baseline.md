# DPR SENTRY — Complete System Baseline

- **Branch / HEAD:** `main @ aba7284` (`827c0b4..aba7284`)
- **Backend Environment:** Python `3.11.17` (`backend\.venv\Scripts\python.exe`), FastAPI `0.165.0`, SQLAlchemy `2.0.58`, Alembic `1.20.1`
- **Frontend Environment:** Node `v24.19.0`, npm `11.17.0`, React 19, TypeScript, Vite `6.4.6`
- **Database & Migrations:** Local dev SQLite (`valid: true` via `config_check`); Alembic head `0010_phase_n_full_authentication (head)`
- **API Route Count:** Local OpenAPI `97` paths vs Live Render `78` paths
- **Test Baseline:** Backend `151 passed, 2 skipped, 0 failed`; Frontend unit tests `7 passed, 0 failed`; `vite build` exit `0`
- **Production Limitations:** Render backend is stale (`78` paths), `VITE_GOOGLE_CLIENT_ID` unset in Vercel, Render Persistent Disk unverified (no `render.yaml`), `backend/Dockerfile` omits `tesseract-ocr`, PostgreSQL live DB/backups unverified from local sandbox.
