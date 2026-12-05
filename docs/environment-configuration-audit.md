# Environment Configuration Audit

- **Backend (`backend/app/core/config.py` + `config_check.py`):**
  - `python -m app.core.config_check` exits `0` (`"valid": true`), masks secrets (`jwt_secret_key`, `ai_api_key`, `standards_admin_token`, `masked_database_url`).
  - Production validators reject weak `JWT_SECRET_KEY` (< 32 chars), `*` `CORS_ORIGINS`, SQLite when `REQUIRE_POSTGRES_IN_PRODUCTION=true`, and `AI_PROVIDER_ENABLED=true` without `AI_API_KEY`.
- **Frontend (`frontend/.env.example` + `apiUtils.ts`):**
  - Requires `VITE_API_BASE_URL=https://dpr-intelligence-api.onrender.com/api/v1` at Vercel build time; no backend secrets in `VITE_*` variables.
- **Render Hosting Env Required:** `APP_ENV=production`, `DB_AUTO_INIT=false`, `REQUIRE_POSTGRES_IN_PRODUCTION=true`, `TRUST_PROXY_HEADERS=true`, `CORS_ORIGINS=https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app`, `JWT_SECRET_KEY`, `DATABASE_URL`, `UPLOAD_STORAGE_DIR` (persistent mount).
