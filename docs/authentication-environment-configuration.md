# Authentication Environment Configuration

## Backend (`backend/.env` / Render)
| Variable | Purpose | Default / Safe Example |
|---|---|---|
| `JWT_SECRET_KEY` | HS256 signing secret (>=32 chars in prod) | `<REQUIRED IN PROD; MASKED>` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Short-lived JWT TTL | `30` |
| `REFRESH_TOKEN_EXPIRE_DAYS` | Standard session TTL (`remember_me=false`) | `1` |
| `REMEMBER_ME_EXPIRE_DAYS` | Persistent session TTL (`remember_me=true`) | `30` |
| `GOOGLE_OAUTH_CLIENT_ID` | Google OIDC `aud` verification | `<PUBLIC CLIENT ID>` |
| `EMAIL_VERIFICATION_REQUIRED` | Require verified email before password login | `false` |
| `FRONTEND_BASE_URL` | Base URL for reset/verification links | `https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app` |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`, `SMTP_USE_TLS` | Optional SMTP delivery for recovery/verification emails | `<OPTIONAL; MASKED>` |

## Frontend (`frontend/.env` / Vercel)
| Variable | Purpose | Safe Example |
|---|---|---|
| `VITE_API_BASE_URL` | Backend API base | `https://dpr-intelligence-api.onrender.com/api/v1` |
| `VITE_GOOGLE_CLIENT_ID` | Public Google OAuth Client ID | `<PUBLIC CLIENT ID>` |
