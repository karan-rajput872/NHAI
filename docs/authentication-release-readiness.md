# Authentication Release Readiness

- **Status:** **`AUTHENTICATION INTEGRATION COMPLETE — LOCAL QUALIFICATION PASSED — EXTERNAL GOOGLE AND PRODUCTION VERIFICATION DOCUMENTED SEPARATELY.`**
- **Migration Required Before Render Deploy:** `alembic upgrade head` (`0009_phase_j_engineering_intelligence` -> `0010_phase_n_full_authentication`, additive columns on `users` + `refresh_sessions`, `external_identities`, `auth_action_tokens`).
- **External Operator Actions Required (Approval Gate):**
  1. Take `pg_dump` backup of Render PostgreSQL and run `alembic upgrade head`.
  2. Configure `GOOGLE_OAUTH_CLIENT_ID` (Render), `VITE_GOOGLE_CLIENT_ID` (Vercel), `FRONTEND_BASE_URL` (Render), and optional `SMTP_*` variables.
  3. Commit, push to GitHub, redeploy Render & Vercel, and verify live Email + Google Sign-In + Remember Me in the deployed browser.
