# Authentication Architecture — DPR Intelligence

## 1. Unified Three-State Model (`DprSessionContext.tsx`)
- **`AUTHENTICATED` (`isRegisteredUser === true`):** Registered email/password or Google OIDC user (`role="ENGINEER"` or `"ADMIN"`/`"REVIEWER"`).
- **`GUEST`:** Isolated server-issued guest workspace (`POST /api/v1/auth/guest`, `is_guest=True`, `role="ENGINEER"`).
- **`UNAUTHENTICATED` / `SESSION_EXPIRED` / `AUTH_ERROR`:** Visitor without active workspace or expired session.

## 2. Token & Remember Me Lifecycle
- **Access Token:** Short-lived HS256 JWT (`ACCESS_TOKEN_EXPIRE_MINUTES=30`).
- **Refresh Token (`refresh_sessions`):** Opaque 48-byte URL-safe token stored as SHA-256 hex digest with `token_family_id`, `remember_me` (`REMEMBER_ME_EXPIRE_DAYS=30` vs `REFRESH_TOKEN_EXPIRE_DAYS=1`), rotation on `POST /api/v1/auth/refresh`, and automatic family revocation on reuse.
- **Storage:** `localStorage` when `remember_me=true` (survives browser close/restart); `sessionStorage` when `remember_me=false` or Guest.
- **Single-Flight Refresh (`api.ts`):** Concurrent `401` responses share one `tryRefreshAccessToken()` call before retrying once.

## 3. API Endpoints (`/api/v1/auth/...`)
- `POST /register`, `POST /login`, `POST /google`, `POST /guest`, `POST /refresh`, `POST /logout`, `POST /logout-all`
- `GET /sessions`, `DELETE /sessions/{session_id}`
- `GET /me`, `PATCH /me`, `POST /change-password`
- `POST /forgot-password`, `POST /reset-password`, `POST /verify-email`, `POST /resend-verification`
- `POST /google/link`, `DELETE /google/link`
