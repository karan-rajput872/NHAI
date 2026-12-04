# PostgreSQL Setup Guide

## 1. Prerequisites & Driver
The backend uses **psycopg v3** (`psycopg[binary]>=3.2.0,<3.3`) with SQLAlchemy 2.0 and Alembic.
Install Python dependencies into the backend virtual environment:
```powershell
cd "C:\Users\KIIT\OneDrive\Documents\DPR-Intelligence\backend"
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## 2. Database & User Creation (SQL Example)
```sql
CREATE USER dpr_user WITH PASSWORD 'REPLACE_WITH_STRONG_PASSWORD';
CREATE DATABASE dpr_intelligence OWNER dpr_user;
GRANT ALL PRIVILEGES ON DATABASE dpr_intelligence TO dpr_user;
```

## 3. Environment Configuration (`.env` Example)
```env
APP_ENV=production
DATABASE_URL=postgresql+psycopg://dpr_user:REPLACE_WITH_STRONG_PASSWORD@HOST:5432/dpr_intelligence?sslmode=require
DB_POOL_SIZE=5
DB_MAX_OVERFLOW=10
DB_POOL_TIMEOUT=30
DB_POOL_RECYCLE=1800
DB_POOL_PRE_PING=true
DB_CONNECT_TIMEOUT=10
SQL_ECHO=false
DB_AUTO_INIT=false
```
> Legacy `postgres://...` and `postgresql://...` URLs are automatically normalized to `postgresql+psycopg://...` while preserving URL-encoded special characters in passwords and SSL query parameters.

## 4. Running Migrations & Starting the Backend (Windows PowerShell)
```powershell
cd "C:\Users\KIIT\OneDrive\Documents\DPR-Intelligence\backend"
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

## 5. Running Conditional PostgreSQL Integration Tests
Set `TEST_POSTGRES_URL` to a **disposable** PostgreSQL test database in the current PowerShell session (never store real credentials in source control):
```powershell
cd "C:\Users\KIIT\OneDrive\Documents\DPR-Intelligence\backend"
$env:TEST_POSTGRES_URL = "postgresql+psycopg://dpr_user:TEST_PASSWORD@localhost:5432/dpr_test"
.\.venv\Scripts\python.exe -m pytest tests/test_phase_e_postgres_integration.py -v
```

## 6. Troubleshooting
- **SSL errors (`sslmode=require`):** Append `?sslmode=require` (or `verify-full` with `sslrootcert=...`) to `DATABASE_URL`.
- **Special characters in password:** URL-encode characters such as `@` (`%40`), `:` (`%3A`), `/` (`%2F`), `#` (`%23`), and `%` (`%25`).
- **`/api/v1/health` returns `503`:** Verify PostgreSQL reachability, firewall/port `5432`, credentials, and `DB_CONNECT_TIMEOUT`.
