# DPR SENTRY — Frontend/Backend API Contract Audit

- **Local OpenAPI (`main @ aba7284`):** `97` paths.
- **Deployed Render OpenAPI (`https://dpr-intelligence-api.onrender.com/openapi.json`):** `78` paths.
- **Classification:** All observed `/auth/register`, `/auth/google`, `/auth/refresh`, `/auth/logout`, `/auth/guest`, `/health/live`, `/health/ready`, `/admin/diagnostics`, and `/projects/{project_id}/extraction` `404` errors on Render are **Deployment drift** (Render is running an older 78-path build while Vercel is running `aba7284`).
- **Local Contract Parity:** Verified via `test_full_authentication.py`, `test_guest_workspace.py`, `test_stage3_extraction.py`, `test_stage4_validation.py`, `test_stage5_observations.py`, `test_stage6_reports.py`, and `frontend/tests/apiUtils.test.mjs`.
