# Phase L — PostgreSQL Migration & Data Integrity Audit

## 1. Migration Graph & Head
- **Alembic Head:** `0009_phase_j_engineering_intelligence (head)` (single head, no branch conflicts).
- **Migration Chain:** `0001_stage1_5_core_schema` -> `0002_phase_b_projects` -> `0003_phase_c_standards_and_validation_project` -> `0004_phase_d_layout_metadata` -> `0005_phase_f_authentication_rbac` -> `0006_phase_g_storage_audit` -> `0007_phase_i_review_workflow` -> `0008_phase_i_residual_hardening` -> `0009_phase_j_engineering_intelligence`.
- **Production Auto-Init Policy:** `should_auto_init_db` returns `False` when `APP_ENV=production` (`DB_AUTO_INIT=false`).

## 2. Live Render PostgreSQL Status
- **Service:** `dpr-intelligence-api` (`https://dpr-intelligence-api.onrender.com`)
- **Health Evidence:** `GET /api/v1/health` returned `{"status":"ok","database":"ok","environment":"production"}`, confirming live PostgreSQL connectivity.
- **OpenAPI Evidence:** `/openapi.json` exposes all Phase A–J endpoints, and `GET /api/v1/projects` returns `401 Unauthorized` cleanly without crashing.
- **Local `TEST_POSTGRES_URL`:** Unavailable on this Windows host (`test_phase_e_postgres_integration.py` skipped locally).

## 3. Safe Production Migration Procedure
1. Take a `pg_dump --format=custom` backup of Render PostgreSQL before running migrations.
2. Run `alembic current` in the Render shell to inspect the applied revision.
3. Run `alembic upgrade head` (additive up to `0009_phase_j_engineering_intelligence`; zero `DROP TABLE` or `TRUNCATE`).
4. Verify `GET /api/v1/admin/diagnostics` (authenticated ADMIN) reports `migration_current: true`.

## 4. Continuity Risk
- Render Free PostgreSQL instances carry an expiration date (2027-01-04 unless upgraded). Upgrade before expiration to prevent database deprovisioning.
