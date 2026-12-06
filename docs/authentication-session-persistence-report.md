# Authentication Session Persistence & Integration Summary

- **Session Persistence:** `backend/app/models/auth_session.py` (`RefreshSessionRecord` in `refresh_sessions`), `POST /api/v1/auth/refresh` rotation with token-family reuse detection, `remember_me` (`30` days) vs standard (`1` day) expiry, and `POST /api/v1/auth/logout` / `POST /api/v1/auth/logout-all` revocation.
- **Frontend Client:** `frontend/src/services/api.ts` routes tokens to `localStorage` (`rememberMe=true`) or `sessionStorage` (`rememberMe=false` / guest), performs single-flight `tryRefreshAccessToken()` on `401`, and avoids treating `403` as expired.
- **Guest Workspace:** Preserved via `POST /api/v1/auth/guest`, `is_guest=True`, and strict owner/guest isolation in project & document routes.
