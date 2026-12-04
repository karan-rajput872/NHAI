# DPR Intelligence — Backend Production Readiness Guide

## 1. Required Environment Variables

Configure via environment variables on your hosting provider (never commit `.env` with real credentials). See `backend/.env.example` for safe placeholders:

| Variable | Default (Dev) | Production Requirement |
| :--- | :--- | :--- |
| `APP_ENV` | `development` | Set to `production` |
| `API_V1_PREFIX` | `/api/v1` | Keep `/api/v1` |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Comma-separated Vercel/frontend origins (wildcard `*` is rejected in `production`) |
| `DATABASE_URL` | `sqlite:///./data/dpr_intelligence.db` | Managed PostgreSQL URL (e.g. `postgresql+psycopg://...`) or persistent-volume SQLite |
| `DB_POOL_SIZE` | `5` | Connection pool size for non-SQLite databases |
| `DB_MAX_OVERFLOW` | `10` | Max overflow connections for non-SQLite databases |
| `DB_POOL_PRE_PING` | `true` | Validates pooled connections before checkout |
| `UPLOAD_STORAGE_DIR` | `data/uploads` | Absolute path on a mounted persistent disk/volume |
| `TEMP_UPLOAD_DIR` | `.tmp_uploads` | Writable temporary directory for bounded upload streaming |
| `MAX_UPLOAD_SIZE_MB` | `25` | Adjust per reverse-proxy body limits |
| `OCR_ENABLED` | `true` | `true` if Tesseract is installed in the container/host, else `false` |
| `TESSERACT_CMD` | `""` | Leave empty if `tesseract` is on `PATH` |
| `OCR_LANGUAGES` | `eng` | e.g. `eng` or `eng+hin` (requires corresponding `.traineddata`) |

---

## 2. CORS Configuration

- `CORSMiddleware` (`backend/app/main.py`) reads `settings.cors_origin_list` from `CORS_ORIGINS`.
- When `APP_ENV=production`, `Settings` explicitly rejects wildcard `"*"` origins.
- `expose_headers=["Content-Disposition"]` is enabled so cross-origin browsers (e.g., Vercel frontend) can read server-generated filenames for `.pdf`, `.docx`, and `.xlsx` report downloads.

---

## 3. Database Configuration & PostgreSQL Compatibility Status

- `Settings.resolved_database_url` normalizes `postgres://` to `postgresql://` and resolves relative SQLite paths under `backend/`.
- `create_db_engine()` (`backend/app/core/database.py`):
  - **SQLite:** Sets `check_same_thread=False` plus `PRAGMA foreign_keys=ON`, `PRAGMA busy_timeout=5000`, and `PRAGMA journal_mode=WAL` on connection.
  - **PostgreSQL / Other:** Configures `pool_size`, `max_overflow`, and `pool_pre_ping=True` without SQLite-only `check_same_thread`.
- **PostgreSQL Compatibility Findings:**
  - All ORM models (`DocumentRecord`, `DocumentPageRecord`, `DocumentTableRecord`, `ExtractedEntityRecord`, `ValidationResultRecord`, `ReviewObservationRecord`, `ObservationEvidenceRecord`) use standard SQLAlchemy 2.x types (`String`, `Integer`, `Float`, `Boolean`, `Text`, `DateTime(timezone=True)`, `JSON`) and explicit `ondelete="CASCADE"` / `"SET NULL"` foreign keys.
  - **Driver Note:** `backend/requirements.txt` does **not** currently include `psycopg[binary]` / `psycopg2-binary`, and live PostgreSQL execution has **not** been tested in this environment. Install a PostgreSQL driver and verify against a staging Postgres instance before cutting over.
  - **Migrations Note:** Schema initialization uses `Base.metadata.create_all()`; Alembic migrations are not yet configured.

---

## 4. Persistent Storage Requirements

- Uploaded PDFs are stored on the local filesystem under `UPLOAD_STORAGE_DIR` using UUID filenames (`<document_id>.pdf`), atomic `os.replace()`, and path-traversal guards (`resolve_safe_storage_path()`).
- **Important:** On stateless/ephemeral PaaS containers (Render free tier, Railway without volume, Cloud Run without GCS/FUSE), local files in `data/uploads/` and local SQLite files are **lost on every restart or redeploy**.
- Production hosting requires **either** a mounted persistent volume at `UPLOAD_STORAGE_DIR` (and `DATABASE_URL` on managed PostgreSQL) **or** a future object-storage adapter (S3/GCS).

---

## 5. Health-Check Behavior

- `GET /api/v1/health` (`backend/app/api/routes/health.py`) executes `SELECT 1` against the active database session:
  - **Healthy:** HTTP `200` with `{"status": "ok", "database": "ok", ...}`.
  - **Database Unavailable:** HTTP `503` with `{"status": "unhealthy", "database": "unavailable", ...}`. No credentials, DSNs, or stack traces are exposed.

---

## 6. Backend Startup Command & Hosting Requirements

```bash
uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}
```
Run from `backend/` (or set `PYTHONPATH=backend`). Install system Tesseract OCR (`tesseract-ocr`, plus `tesseract-ocr-hin` if Hindi OCR is enabled) in the container image if `OCR_ENABLED=true`.

---

## 7. Remaining Production Blockers

1. **No Hosted Backend Provisioned Yet:** A public FastAPI URL must be deployed and configured in Vercel as `VITE_API_BASE_URL`.
2. **PostgreSQL Driver & Live Postgres Verification:** `psycopg[binary]` is not yet in `requirements.txt` and has not been tested against a live PostgreSQL instance.
3. **Ephemeral Filesystem Risk:** Hosting provider must mount a persistent volume for `UPLOAD_STORAGE_DIR` until object storage (S3/GCS) is implemented.
4. **Authentication / RBAC:** Not part of this task; `/api/v1` endpoints remain unauthenticated.
5. **Tesseract Binary in Host Environment:** Real Tesseract OCR requires the OS binary in the production container/host.
