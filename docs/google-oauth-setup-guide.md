# Google OAuth / OIDC Setup Guide

## 1. Google Cloud Console Configuration
1. Create or select a Google Cloud project and configure the **OAuth consent screen** (External, App name: `DPR SENTRY`, Authorized domains: `vercel.app`, `onrender.com`, or your custom domain, plus Privacy Policy & Terms URLs).
2. Create **OAuth 2.0 Client ID** (Application type: **Web application**).
3. Add **Authorized JavaScript origins**:
   - Development: `http://localhost:5173`, `http://127.0.0.1:5173`
   - Production: `https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app`
4. Copy the public **Client ID** (`*.apps.googleusercontent.com`). Do **not** place any Client Secret in React/Vite or GitHub.

## 2. Environment Variables
- **Frontend (Vercel):** `VITE_GOOGLE_CLIENT_ID=<your-google-client-id>.apps.googleusercontent.com`
- **Backend (Render):** `GOOGLE_OAUTH_CLIENT_ID=<your-google-client-id>.apps.googleusercontent.com` (and optionally `GOOGLE_OAUTH_CLIENT_IDS` comma-separated for dev + prod).

## 3. Verification Flow
- Frontend renders official Google Identity Services (`https://accounts.google.com/gsi/client`) via `GoogleSignInButton.tsx` and sends the returned OIDC `credential` ID token to `POST /api/v1/auth/google`.
- Backend verifies RS256 signature against Google's JWKS (`https://www.googleapis.com/oauth2/v3/certs`), `iss`, `aud`, `exp`, and `email_verified === true`.
