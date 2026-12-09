# Ultimate Project Audit & Critical Bug Register
- `BUG-01 (Critical)`: `inspect_database_schema_revision()` trusted `alembic_version` without verifying schema tables/columns -> **Fixed** in `backend/app/core/migrations.py`.
- `BUG-02 (Critical)`: `/api/v1/health/ready` reported `ready` even when `0010` schema was missing -> **Fixed** in `backend/app/api/routes/health.py` (`database_schema`, `migration`, `storage_persistent`, `process`).
- `BUG-03 (Critical, Prod)`: Render `POST /api/v1/auth/guest` returns `500` until Render deploys `50124c3`+ and applies `0010_phase_n_full_authentication` to PostgreSQL.
- `BUG-04 (High, External)`: Supabase S3 returned `SignatureDoesNotMatch — HTTP 403`; local demo uses `DOCUMENT_STORAGE_BACKEND=local`.
