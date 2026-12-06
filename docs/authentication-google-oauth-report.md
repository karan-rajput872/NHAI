# Authentication Google OAuth Report

- **Frontend:** `frontend/src/components/auth/GoogleSignInButton.tsx` uses Google Identity Services (`https://accounts.google.com/gsi/client`) with `VITE_GOOGLE_CLIENT_ID` and sends the credential to `POST /api/v1/auth/google`.
- **Backend:** `backend/app/core/security.py` (`verify_google_id_token`) and `backend/app/services/auth_service.py` (`authenticate_or_register_google`, `link_google_identity`, `unlink_google_identity`) verify RS256 signatures via Google JWKS, `iss`, `aud`, `exp`, `email_verified`, and stable `sub`.
- **Status:** Verified locally with mocked Google ID tokens (`test_google_oidc_registration_linking_and_unlink_guard`). Live production Google Sign-In is `BLOCKED` pending `VITE_GOOGLE_CLIENT_ID` on Vercel, `GOOGLE_OAUTH_CLIENT_ID` on Render, and Render/Vercel redeploys.
