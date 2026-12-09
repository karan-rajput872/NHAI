# Production Database Forensic Report
- **Local Alembic Head:** `0010_phase_n_full_authentication` (`155` backend tests passing, `test_phase_j_migrations.py` `3/3` passing).
- **Render PostgreSQL Status:** Unreachable directly from local sandbox; live `POST /api/v1/auth/guest` `500` indicates `0010` schema changes (`users.has_password`, `auth_provider`, `email_verified`, `is_guest`, `refresh_sessions`, `external_identities`, `auth_action_tokens`) are not yet applied on Render PostgreSQL.
- **Safety:** `env.py` (`50124c3`) widens `alembic_version.version_num` to `VARCHAR(128)`; `migrations.py` (`f83a301`) independently verifies tables/columns; `/api/v1/health/ready` returns `503` if schema is incompatible.
