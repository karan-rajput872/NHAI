# Phase E — Database Architecture

## 1. Supported Database Engines
- **SQLite (Development & Single-Node Local):** Default backend (`sqlite:///./data/dpr_intelligence.db`), with `check_same_thread=False`, `PRAGMA foreign_keys=ON`, `PRAGMA busy_timeout=5000`, and `PRAGMA journal_mode=WAL` isolated strictly to `sqlite3` DBAPI connections (`backend/app/core/database.py`).
- **PostgreSQL (Development & Production):** Uses `psycopg` v3 (`psycopg[binary]>=3.2.0,<3.3`) with `postgresql+psycopg://...` dialect URLs, connection pooling, `pool_pre_ping=True`, configurable `connect_timeout`, and SSL parameters supplied in the URL query string.

## 2. Database URL Normalization (`backend/app/core/config.py`)
`normalize_database_url(raw_url, ensure_sqlite_parent=False)` uses `sqlalchemy.engine.make_url`:
- Rewrites `postgres://`, `postgresql://`, and `postgresql+psycopg2://` to `postgresql+psycopg://`.
- Preserves URL-encoded credentials (including special characters `@`, `:`, `/`, `%`, `#`), query parameters (`?sslmode=require`, `application_name`, etc.), host, port, and database name.
- Preserves `sqlite:///:memory:` and resolves relative SQLite file paths against `BACKEND_ROOT`.
- Never includes raw URLs or passwords in exception messages or logs (`masked_database_url` masks passwords via `hide_password=True`).

## 3. Centralized Configuration & Engine Factory
`Settings` (`backend/app/core/config.py`) exposes:
- `DATABASE_URL` (default `sqlite:///./data/dpr_intelligence.db`)
- `DB_POOL_SIZE` (default `5`)
- `DB_MAX_OVERFLOW` (default `10`)
- `DB_POOL_TIMEOUT` (default `30`)
- `DB_POOL_RECYCLE` (default `1800`)
- `DB_POOL_PRE_PING` (default `true`)
- `DB_CONNECT_TIMEOUT` (default `10`)
- `SQL_ECHO` (default `false`)
- `DB_AUTO_INIT` (default `None`: auto-enabled in development, **always disabled in production** via `should_auto_init_db`)

`create_db_engine(...)` separates dialect arguments cleanly:
- SQLite receives `connect_args={"check_same_thread": False}` and `echo=sql_echo` (no PostgreSQL pool arguments).
- PostgreSQL receives `pool_size`, `max_overflow`, `pool_timeout`, `pool_recycle`, `pool_pre_ping`, `connect_args={"connect_timeout": connect_timeout}`, and `echo=sql_echo`.

## 4. Session Lifecycle, Transactions & Health Check
- `get_db()` (`backend/app/core/database.py`) yields a `SessionLocal` session, rolls back on unhandled exceptions, and always closes the session in `finally` to return connections to the pool.
- `/api/v1/health` (`backend/app/api/routes/health.py`) executes `SELECT 1` and returns `503 Service Unavailable` with `"database": "unavailable"` on failure without exposing credentials, URLs, or stack traces.

## 5. Model Compatibility & Referential Integrity
All 9 tables across 8 model files use portable SQLAlchemy types (`String(36)` UUIDs, `JSON`, `Float`, `Integer`, `Boolean`, `Text`, `DateTime(timezone=True)` with UTC `utc_now` defaults):
- `projects.id` -> `documents.project_id` (`ON DELETE SET NULL`) and `validation_results.project_id` (`ON DELETE SET NULL`): deleting a project unassigns documents and validation results without deleting stored PDFs or historical records.
- `documents.id` -> `document_pages`, `document_tables`, `extracted_entities`, `validation_results`, `review_observations`, `observation_evidences` (`ON DELETE CASCADE`).
