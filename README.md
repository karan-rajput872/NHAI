# DPR Intelligence — NHAI Innovation Hackathon 8.0

AI-assisted highway Detailed Project Report (DPR) validation system.

## Current Stage: Stages 2–6 (Document Management, OCR, Extraction, Validation, Observations & Reporting)

- **Backend**: FastAPI + SQLAlchemy 2.x (SQLite / PostgreSQL with Alembic) + PyMuPDF + `pdfplumber` + optional Tesseract OCR + Pydantic + ReportLab / `python-docx` / `openpyxl`.
- **Frontend**: React + TypeScript + Vite + Tailwind CSS + Lucide React.
- **Capabilities**:
  - Secure streaming PDF upload with category tagging, size/signature validation, and UUID-based private storage.
  - Persistent SQLite/PostgreSQL storage (via Alembic migrations) for projects, documents, 1-based page text, layout metadata, extracted tables, structured entities, validation results, review observations, evidences, and standards sources.
  - Deterministic engineering extraction, conservative cross-document/consistency validation with a `VERIFIED` standards gate, human review workflow, and downloadable PDF/DOCX/Excel reports.
  - Backward-compatible `POST /api/v1/documents/process` and database-backed `GET /api/v1/health` endpoints.

## Documentation

- [Stage 2 Implementation](docs/stage-2-implementation.md)
- [Project Management API](docs/project-management-api.md)
- [OCR Implementation](docs/ocr-implementation.md)
- [Database Architecture](docs/phase-e-database-architecture.md)
- [Database Migrations](docs/database-migrations.md)
- [PostgreSQL Setup](docs/postgresql-setup.md)
- [Security and Data Handling](docs/security-and-data-handling.md)

## Setup & Run Instructions (PowerShell)

### 1. Backend

```powershell
cd backend
copy .env.example .env
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Run backend tests:

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

### 2. Frontend

```powershell
cd frontend
copy .env.example .env
npm install
npm run dev
```

Verify frontend TypeScript and production build:

```powershell
cd frontend
npm run build
```
