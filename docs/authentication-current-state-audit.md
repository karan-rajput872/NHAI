# Authentication Current-State Audit — Phase 0

## 1. Repository & Migration Baseline
- **Branch / Commit:** `main` @ `d4d53d8a268b29c31cb73c0a8d8b018427d0efac`
- **Alembic Head:** `0009_phase_j_engineering_intelligence (head)`
- **Python Auth Dependencies:** `PyJWT 2.15.1`, `httpx 0.29.0`, `pwdlib[argon2]`, `sqlalchemy 2.x`

## 2. Existing Authentication Architecture
- **Backend Routes (`backend/app/api/routes/auth.py`):**
  - `POST /api/v1/auth/login` (email + password -> short-lived HS256 JWT)
  - `POST /api/v1/auth/guest` (rate-limited -> unique `guest-<uuid>@guest.dpr.local`, `role="ENGINEER"`, JWT)
  - `GET /api/v1/auth/me` (Bearer JWT -> `UserResponse`)
- **Models (`backend/app/models/user.py`):** `UserRecord` (`users` table) with `id`, `email`, `hashed_password`, `full_name`, `role` (`ADMIN`, `ENGINEER`, `REVIEWER`), `is_active`, `created_at`, `updated_at`, `last_login_at`.
- **Security (`backend/app/core/security.py`):** Argon2id (`pwdlib`), HS256 JWT (`30` min default via `ACCESS_TOKEN_EXPIRE_MINUTES`).
- **Ownership (`backend/app/core/authorization.py`):** `authorize_project_read`, `authorize_project_write`, `authorize_document_read` enforcing `owner_user_id`, `ProjectMembershipRecord`, and `ADMIN` role.
- **Frontend (`DprSessionContext.tsx`, `api.ts`, `authService.ts`):**
  - Token stored in `sessionStorage` (`dpr_access_token`) only — lost when closing the browser.
  - `/login` currently redirects to `/dashboard` (`App.tsx`) and `Sidebar.tsx`/`Topbar.tsx` have no registration, Google Sign-In, Remember Me, Forgot Password, Email Verification, or Account Profile/Settings pages.

## 3. Missing Features Identified (Phases 1–12)
1. Public self-registration (`POST /api/v1/auth/register`) + `/register` page.
2. Refresh sessions & Remember Me (`refresh_sessions` table, `POST /api/v1/auth/refresh`, `POST /api/v1/auth/logout`, `POST /api/v1/auth/logout-all`, `GET /api/v1/auth/sessions`, `DELETE /api/v1/auth/sessions/{id}`) with token rotation & reuse detection.
3. Google OAuth/OIDC (`POST /api/v1/auth/google`, `POST /api/v1/auth/google/link`, `DELETE /api/v1/auth/google/link`) verified via Google JWKS RS256 + `google_sub` (`external_identities` table) & safe account-linking policy.
4. Forgot / Reset Password (`POST /api/v1/auth/forgot-password`, `POST /api/v1/auth/reset-password`) & Email Verification (`POST /api/v1/auth/verify-email`, `POST /api/v1/auth/resend-verification`) using hashed single-use tokens (`auth_action_tokens` table) and optional SMTP delivery (gracefully flagged when SMTP is not configured).
5. User Profile & Account Settings (`/account` page, `PATCH /api/v1/auth/me`, `POST /api/v1/auth/change-password`).
6. Additive Alembic migration `0010_phase_n_full_authentication` compatible with both PostgreSQL and SQLite.

## 4. Recommended Implementation Sequence
1. Backend configuration (`Settings` in `config.py`: Google Client ID, refresh/remember-me TTLs, SMTP optional settings) + ORM models (`UserRecord` additive columns + `RefreshSessionRecord`, `ExternalIdentityRecord`, `AuthActionTokenRecord`) + Alembic migration `0010`.
2. Backend auth/session/Google/recovery/profile services & routes (`auth.py`).
3. Frontend centralized auth provider (`DprSessionContext.tsx` + `api.ts` single-flight refresh & `localStorage`/`sessionStorage` persistence for Remember Me), `LoginPage.tsx`, `RegisterPage.tsx`, `ForgotPasswordPage.tsx`, `ResetPasswordPage.tsx`, `VerifyEmailPage.tsx`, `AccountSettingsPage.tsx`, and `Sidebar.tsx`/`Topbar.tsx` integration preserving Guest Workspace & all DPR modules.
4. Comprehensive backend, frontend, and integration tests + documentation.
