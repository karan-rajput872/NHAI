# Guest Workspace Root-Cause Report
- **Live Failing Request:** `POST https://dpr-intelligence-api.onrender.com/api/v1/auth/guest` -> `HTTP 500 Internal Server Error` (`request_id: aa258612-b32d-40da-a9b0-fa0b99488a05`).
- **Live `/api/v1/health/ready` Evidence:** Still returns the pre-`f83a301` payload without `database_schema` / `migration` fields, confirming Render has not yet deployed `f83a301` / completed PostgreSQL migration `0010_phase_n_full_authentication`.
- **Frontend Fixes Applied:** `apiUtils.ts` now surfaces `(Request ID: ...)` on JSON error responses, `Topbar.tsx` transitions `Connecting Guest...` -> `Guest Unavailable` when `authError` is set, and `OverviewPage.tsx` distinguishes loading (`...`), error (`!`), and empty (`0`) project counts.
