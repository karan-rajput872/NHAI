# Demo Workspace Recovery Report

## 1. Exact Cause of `Not Found`
- **Initiating Flow:** `DprSessionContext.tsx` checks `GET /api/v1/health` (`200 OK`) and then calls `createGuestSession()` -> `POST /api/v1/auth/guest`.
- **Live Render Failure:** `https://dpr-intelligence-api.onrender.com/openapi.json` has `78` paths (`Has /api/v1/auth/guest: False`), so `POST /api/v1/auth/guest` returns `HTTP 404` (`{"detail":"Not Found"}`).
- **UI Impact:** Prior to `8174bd2`, `AppLayout.tsx` replaced `<Outlet />` on every route with `<ErrorState title="Demo Workspace Unavailable" message="Not Found" />`. Commit `8174bd2` changed `AppLayout.tsx` to a non-blocking top banner with a working **Retry** button (`recheckHealth().then(() => retryGuestSession())`).
- **Local Unmanaged SQLite Finding:** Running `uvicorn` against the legacy `backend/data/dpr_intelligence.db` (which has 7 pre-Alembic tables and no `users` table) causes `POST /api/v1/auth/guest` to fail with `sqlite3.OperationalError: no such table: users`. Starting local `uvicorn` with `$env:DATABASE_URL="sqlite:///./data/dpr_local_demo.db"` initializes all `0010_phase_n_full_authentication` tables cleanly.

## 2. Session Persistence & Isolation
- Guest Bearer JWT is stored in `sessionStorage` (`dpr_access_token`), surviving page reloads within the tab.
- Each guest receives an isolated `ENGINEER` UUID (`is_guest=True`, `auth_provider="guest"`), verified `403 Forbidden` on `/api/v1/admin/*` and cross-guest projects/documents/downloads.
