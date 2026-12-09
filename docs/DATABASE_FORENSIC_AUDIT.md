# Database Forensic Audit & Production Migration Plan

- **Root Cause Fixed in `migrations.py`:** `inspect_database_schema_revision()` previously returned `already_stamped` whenever `alembic_version` was non-empty without verifying that required tables/columns actually existed. It now independently validates `existing_tables` and `columns_by_table` against the revision spec, returning `status="incompatible"` with `missing_tables` / `missing_columns` if drifted.
- **Root Cause Fixed in `health.py`:** `readiness_probe()` now calls `check_runtime_schema_compatibility(db.get_bind())` and returns `503 not_ready` with `dependencies.database_schema == "incompatible"` if any `0010` table/column is missing.
- **Render PostgreSQL Plan:**
  1. Take `pg_dump --format=custom --file=dpr_pre_0010.dump "$DATABASE_URL"` and verify with `pg_restore --list`.
  2. Ensure Render Start Command runs `python -m app.core.migrations --stamp && alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT` (with `env.py` widening `alembic_version.version_num` to `VARCHAR(128)`).
  3. Verify `GET /api/v1/health/ready` reports `database_schema: "compatible"` and `migration: "current"`, and `POST /api/v1/auth/guest` returns `200 OK`.
