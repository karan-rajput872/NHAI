# DPR SENTRY — Resumable Project State

1. **NHAI Problem Statement & Objective:** AI-enabled DPR appraisal and engineering review platform extracting structured data with page provenance, validating against deterministic IRC/MoRTH rules, comparing across documents, generating evidence-backed observations, and exporting PDF/DOCX/XLSX/JSON reports.
2. **Architecture & Stack:** React 19 + TypeScript + Vite (`frontend/`) -> FastAPI `0.165.0` + Python `3.11.17` + SQLAlchemy `2.0.58` + Alembic `1.20.1` (`backend/`) -> PostgreSQL (prod) / SQLite (local/test) + Local/Supabase S3 storage (`boto3 1.44.19`).
3. **Accepted Phases A–M:** Standards Register, Source Verification, 16-rule RuleRegistry, Cross-Document matching, Human Review, Risk Intelligence, Analytics, Exports, Observability.
4. **Current Git State:** `main @ 8174bd2` (with local-only `frontend/tsconfig.app.tsbuildinfo`, `backend/direct_uvicorn_test.py`, and Phase 15 audit markdown files).
5. **Frontend Architecture & Demo Mode:** `DEMO_GUEST_MODE` (`frontend/src/config/demoMode.ts`, `VITE_DEMO_MODE !== 'false'`) redirects `/login` and `/register` to `/dashboard` and auto-initializes `POST /api/v1/auth/guest` via `DprSessionContext.tsx`; `AppLayout.tsx` renders all pages with a non-blocking banner if guest init fails; `api.ts` enforces a `30s` request timeout.
6. **Backend & API Contracts:** `98` local OpenAPI paths vs `78` deployed Render paths.
7. **Database & Migrations:** Local Alembic head is `0010_phase_n_full_authentication`; **important local caveat:** `backend/data/dpr_intelligence.db` is a legacy unmanaged SQLite file missing `users`/`projects`, so local dev must set `$env:DATABASE_URL="sqlite:///./data/dpr_local_demo.db"`.
8. **Storage Architecture:** `DOCUMENT_STORAGE_BACKEND=local` (local dev) or `supabase_s3` (`object_storage_service.py`; live creds previously failed `SignatureDoesNotMatch — HTTP 403`).
9. **Test History:** Backend `154 passed, 2 skipped, 0 failed`; Frontend `7 passed, 0 failed`; `vite build` exit `0`; live local `uvicorn` 2-document E2E passed.
10. **Exact Continuation Instructions:**
    - Local run: `$env:DATABASE_URL="sqlite:///./data/dpr_local_demo.db"; $env:DOCUMENT_STORAGE_BACKEND="local"; .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000` + `npm run dev` in `frontend/`.
    - Production unblock: Deploy `main @ 8174bd2` to Render (with `pg_dump` backup + `alembic upgrade head` `0010` + `CORS_ORIGINS=https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app`).
