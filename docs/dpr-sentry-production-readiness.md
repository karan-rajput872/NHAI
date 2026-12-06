# DPR SENTRY — Production Release Readiness
- **Verdict:** `IMPLEMENTATION COMPLETE — EXTERNAL RELEASE VERIFICATION PENDING`
- **Blocking Actions (Require User Approval & Dashboard Access):**
  1. Redeploy Render backend (`dpr-intelligence-api`) to `main @ aba7284` and run `alembic upgrade head` (`0010_phase_n_full_authentication`).
  2. Configure Render env vars (`CORS_ORIGINS`, `GOOGLE_OAUTH_CLIENT_ID`, `FRONTEND_BASE_URL`, `JWT_SECRET_KEY`, `DATABASE_URL`) and verify Persistent Disk mount + `pg_dump` backup schedule.
  3. Set `VITE_GOOGLE_CLIENT_ID` on Vercel and trigger a fresh Vercel production build/deploy.
  4. Verify live browser E2E registration, login, Google Sign-In, Remember Me, Guest workspace, and PDF upload.
