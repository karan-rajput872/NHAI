# Authentication Test Report

- **Backend Auth & Integration Tests (`backend/tests/test_full_authentication.py`):**
  - `test_registration_login_remember_me_rotation_and_reuse_detection`: Verifies `/auth/register`, `409` duplicate email, `/auth/login` (`remember_me=True`), `/auth/refresh` rotation, token-family reuse revocation (`401`), `/auth/me` profile update, and `ADMIN` `403` boundary.
  - `test_google_oidc_registration_linking_and_unlink_guard`: Verifies `/auth/google` (with mocked `verify_google_id_token` claims), `has_password=False`, unlink guard (`400`), and repeat login identity reuse.
  - `test_password_reset_email_verification_and_cross_user_isolation`: Verifies `/auth/forgot-password`, single-use `/auth/verify-email` & `/auth/reset-password`, and guest-vs-registered `403` isolation.
- **Frontend API Utility Tests (`frontend/tests/apiUtils.test.mjs`):** `7 passed, 0 failed`.
- **Frontend Production Build (`npm run build`):** `tsc -b && vite build` passed (`0` errors, `11.03s`, `dist/assets/index-BUQ0OCAq.js 429.49 kB`).
- **External Limitation:** Live Google OAuth popup flow requires real `VITE_GOOGLE_CLIENT_ID` / `GOOGLE_OAUTH_CLIENT_ID` credentials in Google Cloud Console (`BLOCKED` without operator credentials).
