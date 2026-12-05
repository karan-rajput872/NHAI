# DPR Intelligence — Production Readiness & Release Gates

- **Executive Verdict:** `LOCAL RECOVERY VERIFIED — EXTERNAL PRODUCTION RELEASE BLOCKED PENDING APPROVAL`
- **Deployment Plan (Requires Explicit User Approval):**
  1. Commit and push local changes (`backend/app/schemas/extraction.py`, `backend/app/api/routes/projects.py`, `backend/tests/test_guest_workspace.py`, `frontend/src/...`, `docs/dpr-intelligence-*.md`) to GitHub `main`.
  2. Verify Render env (`DATABASE_URL`, `REQUIRE_POSTGRES_IN_PRODUCTION=true`, `UPLOAD_STORAGE_DIR` on Persistent Disk, `JWT_SECRET_KEY`, `CORS_ORIGINS`), take `pg_dump` backup, check `alembic_version`, run `alembic upgrade head` (`0009`), and **redeploy Render** from `main`.
  3. Redeploy **Vercel Production** (`https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app`) with `VITE_API_BASE_URL=https://dpr-intelligence-api.onrender.com/api/v1`.
  4. Verify live browser E2E (guest init, 5-PDF upload, structured extraction, cross-document comparison, review, risk intelligence, exports, and `403` on Admin Diagnostics for guests).
- **Safety Confirmation:** Zero unauthorized Git commits/pushes, zero deployments, zero production DB/migration/storage changes occurred.
