# DPR SENTRY — Emergency Website Audit Baseline

**Date:** 2026-12-06T20:32+05:30  
**Branch & HEAD:** `main @ 8174bd2`  
**Local Uncommitted Files:** `M frontend/tsconfig.app.tsbuildinfo`, `?? backend/direct_uvicorn_test.py`

## System Baseline
- **Frontend:** React 19 + TypeScript + Vite (`frontend/`), `DEMO_GUEST_MODE=true` (`AppLayout.tsx` non-blocking guest banner as of `8174bd2`). Deployed Vercel URL: `https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app/dashboard`.
- **Backend:** FastAPI `0.165.0` (`backend/`), `98` local OpenAPI paths (`backend\.venv\Scripts\python.exe`). Deployed Render URL (`https://dpr-intelligence-api.onrender.com`): `78` OpenAPI paths (`POST /api/v1/auth/guest` returns `404 Not Found`).
- **Database & Migrations:** Local SQLite (`0010_phase_n_full_authentication (head)`); production PostgreSQL revision unverified (`BLOCKED`).
- **Storage:** Local `DOCUMENT_STORAGE_BACKEND=local`; Supabase S3 adapter implemented & tested with mocked S3 (`SignatureDoesNotMatch — HTTP 403` previously observed on live creds).
- **Initial Failure Symptom:** Deployed Render (`78` paths) lacks `POST /api/v1/auth/guest`, causing the live Vercel site to show `Guest Session Pending Backend Deployment` / `Demo Workspace Unavailable: Not Found`.
