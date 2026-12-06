# DPR SENTRY — CORS and Google OAuth Report
- **CORS:** `backend/app/core/config.py` and `backend/app/main.py` (`aba7284`) normalize/validate `CORS_ORIGINS` and emit `Access-Control-Allow-Origin` on `500` responses for allowed origins. Render `CORS_ORIGINS` must include `https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app,https://highwayauthority.vercel.app`.
- **Google OAuth:** `GoogleSignInButton.tsx` + `POST /api/v1/auth/google` verified locally with mocked tokens; live Google OAuth is `BLOCKED` pending `VITE_GOOGLE_CLIENT_ID` (Vercel) and `GOOGLE_OAUTH_CLIENT_ID` (Render).
