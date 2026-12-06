# DPR SENTRY — Recovery Status

**Date:** 2026-12-06T20:11+05:30  
**Verdict:** `PARTIALLY RECOVERED — LOCAL DEMO VERIFIED`

---

## 1. Current Incident & Root Cause
- **Incident:** Deployed Vercel website (`https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app/dashboard`) loads health data, shows the loading/timing indicator (`Initializing isolated guest demo workspace...`), and fails with `Demo Workspace Unavailable: Not Found`.
- **Root Cause:** Vercel deployed `main @ a0b37aa` (which enables `DEMO_GUEST_MODE` and calls `POST /api/v1/auth/guest` after `GET /api/v1/health`), while the Render backend (`https://dpr-intelligence-api.onrender.com`) is still running an older **78-path** build (`POST /api/v1/auth/guest` returns `404 Not Found`).

## 2. Repository Branch, Commit & Working Tree
- **Branch & Base Commit:** `main @ a0b37aa`
- **Files Changed Locally (Uncommitted):**
  - `frontend/src/services/api.ts` — Added bounded `30s` request timeout (`AbortSignal.timeout(30000)`) and explicit timeout error message in `requestJson`.
  - `frontend/tsconfig.app.tsbuildinfo` (build cache), `backend/direct_uvicorn_test.py` (untracked test helper), plus recovery reports (`RECOVERY_BASELINE_REPORT.md`, `RECOVERY_STATUS.md`, `RESUMABLE_PROJECT_STATE.md`, `RECOVERY_TEST_MATRIX.md`, `FINAL_RECOVERY_REPORT.md`).
- **Files Not Changed:** All backend routes, models, Alembic migrations (`0010_phase_n_full_authentication`), RuleRegistry, extraction, validation, and report generators remain intact.

## 3. Current System Status
- **Local Demo:** Verified end-to-end (`154` backend tests passed, `7` frontend unit tests passed, `vite build` clean, live local `uvicorn` 2-document E2E verified).
- **Live Render Production:** Stale (`78` paths vs `98` local paths; `/api/v1/auth/guest`, `/api/v1/health/live`, `/api/v1/health/ready`, `/api/v1/admin/diagnostics`, `/api/v1/documents/{id}/download`, `/api/v1/projects/{id}/extract*` return `404`).

## 4. Exact Next Steps
1. Approve committing/pushing `frontend/src/services/api.ts` + recovery docs to `origin/main` (if desired).
2. On Render: take a `pg_dump --format=custom` backup, run `alembic upgrade head` (`0010_phase_n_full_authentication`), set `CORS_ORIGINS=https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app`, deploy `main`, and verify `98` OpenAPI paths + `POST /api/v1/auth/guest`.
3. Resolve Supabase S3 `SignatureDoesNotMatch` credentials (or configure a Render Persistent Disk) before enabling durable production uploads.
