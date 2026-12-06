# Google OAuth Configuration Report

## 1. Implementation Architecture
- **Frontend:** Google Identity Services (`https://accounts.google.com/gsi/client`) in `frontend/src/components/auth/GoogleSignInButton.tsx`, reading `import.meta.env.VITE_GOOGLE_CLIENT_ID`.
- **Backend:** `POST /api/v1/auth/google` and `POST/DELETE /api/v1/auth/google/link` in `backend/app/api/routes/auth.py` and `backend/app/services/auth_service.py`, verifying ID tokens via `PyJWT` (`PyJWKClient("https://www.googleapis.com/oauth2/v3/certs")`) in `backend/app/core/security.py`.

## 2. Google Cloud Console Setup Required
1. Create or select a Google Cloud project and configure the **OAuth consent screen** (External/Internal, app name `DPR SENTRY`, authorized domain `vercel.app` or custom domain).
2. Create an **OAuth 2.0 Client ID** of type **Web application**.
3. Add **Authorized JavaScript origins** (origins only, no `/login` path):
   - `https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app`
   - `https://highwayauthority.vercel.app`
   - `http://localhost:5173`
   - `http://127.0.0.1:5173`
4. **Authorized redirect URIs:** Not required for the Google Identity Services credential callback (`window.google.accounts.id.initialize`), as no redirect flow is used.

## 3. Environment Variables Required
- **Vercel (Frontend Build-Time):** `VITE_GOOGLE_CLIENT_ID=<public-google-client-id>` (requires redeploy after setting).
- **Render (Backend Runtime):** `GOOGLE_OAUTH_CLIENT_ID=<same-public-google-client-id>` (no client secret needed for ID-token verification).
