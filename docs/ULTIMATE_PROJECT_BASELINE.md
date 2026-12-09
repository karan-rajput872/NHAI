# DPR SENTRY — Ultimate Project Baseline (`main @ 50124c3`)

- **Repository:** `https://github.com/karan-rajput872/NHAI` (`main @ 50124c3`)
- **Frontend:** React 19 + TypeScript + Vite (`frontend/`), `DEMO_GUEST_MODE=true` (`frontend/src/config/demoMode.ts`), Vercel URL `https://highwayauthority-git-main-priyanshukaran25-5139.vercel.app`
- **Backend:** FastAPI `0.165.0` + SQLAlchemy `2.0.58` + Alembic `1.20.1` (`backend/`), `98` OpenAPI paths, Render URL `https://dpr-intelligence-api.onrender.com`
- **Alembic Head:** `0010_phase_n_full_authentication`
- **Storage:** `DOCUMENT_STORAGE_BACKEND=local` (local dev) / `supabase_s3` (`object_storage_service.py` via `boto3`)
