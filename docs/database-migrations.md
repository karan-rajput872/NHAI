# Database Migrations Guide (Alembic)

## 1. Alembic Structure
- `backend/alembic.ini` — Alembic configuration (`script_location = alembic`, `path_separator = os`).
- `backend/alembic/env.py` — Imports `Base.metadata` and all 8 ORM model modules directly without calling `create_app()` or `init_db()`. Resolves `DATABASE_URL` via `get_settings().resolved_database_url` (or `-x db_url=...` / `sqlalchemy.url`). Uses `render_as_batch=True` for SQLite.
- `backend/alembic/versions/` — Sequential migration chain:
  1. `0001_stage1_5_core_schema` — Core 7 tables (`documents`, `document_pages`, `document_tables`, `extracted_entities`, `validation_results`, `review_observations`, `observation_evidences`).
  2. `0002_phase_b_projects` — `projects` table + `documents.project_id` FK (`ON DELETE SET NULL`).
  3. `0003_phase_c_standards_and_validation_project` — `standards_sources` table + `validation_results.project_id` FK (`ON DELETE SET NULL`).
  4. `0004_phase_d_layout_metadata` — `document_pages.layout_metadata` (`JSON`).
  5. `0005_phase_f_authentication_rbac` — `users` + ownership/RBAC columns.
  6. `0006_phase_g_storage_audit` — `storage_cleanup_audits`.
  7. `0007_phase_i_review_workflow` — `finding_reviews` + `finding_review_actions`.
  8. `0008_phase_i_residual_hardening` — review/ownership hardening.
  9. `0009_phase_j_engineering_intelligence` — `risk_assessments`, `risk_correlations`, `risk_actions`, `risk_explanations`.
  10. `0010_phase_n_full_authentication` — `users` (`has_password`, `auth_provider`, `email_verified`, `is_guest`), `refresh_sessions`, `external_identities`, `auth_action_tokens` (current head).

## 2. Backup-First Workflow (Windows PowerShell)
Always back up an existing SQLite database before running migrations or stamping:
```powershell
cd "C:\Users\KIIT\OneDrive\Documents\DPR-Intelligence\backend"
Copy-Item ".\data\dpr_intelligence.db" ".\data\dpr_intelligence.db.bak_$(Get-Date -Format 'yyyyMMdd_HHmmss')"
```

## 3. Fresh Database Initialization
```powershell
cd "C:\Users\KIIT\OneDrive\Documents\DPR-Intelligence\backend"
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
```

## 4. Adopting an Existing Pre-Alembic SQLite Database
Never blindly run `alembic upgrade head` or `alembic stamp head` on an existing populated database. Use the schema-verified adoption helper (`backend/app/core/migrations.py`):

1. **Inspect only (read-only):**
```powershell
cd "C:\Users\KIIT\OneDrive\Documents\DPR-Intelligence\backend"
.\.venv\Scripts\python.exe -m app.core.migrations
```
2. **Stamp only if `status=matched`:**
```powershell
.\.venv\Scripts\python.exe -m app.core.migrations --stamp
```
3. **Upgrade any remaining revisions to head:**
```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
```
- **When to use `--stamp`:** Only when `verify_and_stamp_baseline` reports `status=matched` with an exact historical revision (`0001`–`0004`).
- **When NOT to use `--stamp`:** Never stamp an `empty` database (run `alembic upgrade head` instead) or an `incompatible` database (resolve missing tables/columns first).

## 5. Common Alembic Commands (Windows PowerShell)
```powershell
cd "C:\Users\KIIT\OneDrive\Documents\DPR-Intelligence\backend"
.\.venv\Scripts\python.exe -m alembic --version
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m alembic history
.\.venv\Scripts\python.exe -m alembic heads
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic revision --autogenerate -m "describe_schema_change"
.\.venv\Scripts\python.exe -m alembic downgrade -1
```
> **Warning:** Do not run `alembic downgrade base` on a populated database—it drops all tables.

## 6. Production Deployment Procedure
In production (`APP_ENV=production`), `should_auto_init_db` is always `False` so web workers never race to create or migrate tables:
1. Set `DATABASE_URL` and production settings.
2. Back up the database (`pg_dump` for PostgreSQL or file copy for SQLite).
3. Run `.\.venv\Scripts\python.exe -m alembic upgrade head` once as a deployment step.
4. Verify `.\.venv\Scripts\python.exe -m alembic current` equals `0004_phase_d_layout_metadata (head)`.
5. Start FastAPI/Uvicorn workers and verify `/api/v1/health`.
