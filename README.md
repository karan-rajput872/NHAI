# DPR Intelligence — NHAI Innovation Hackathon 8.0

AI-assisted highway Detailed Project Report (DPR) validation system.

## Current Stage: Stage 2 (Persistent Document Management & Extraction)

- **Backend**: FastAPI + SQLAlchemy 2.x (SQLite) + PyMuPDF + `pdfplumber` + Pydantic.
- **Frontend**: React + TypeScript + Vite + Tailwind CSS + Lucide React.
- **Capabilities**:
  - Secure PDF upload with category tagging, size/signature validation, and UUID-based private storage.
  - Persistent SQLite storage for documents, 1-based page text, and structured extracted tables.
  - Paginated document library with search, category/status filters, detail inspection, page-by-page text viewer, structured HTML table viewer, and safe deletion.
  - Backward-compatible `POST /api/v1/documents/process` and `GET /api/v1/health` endpoints.

## Documentation

- [Stage 2 Implementation](docs/stage-2-implementation.md)
- [Database Schema](docs/database-schema.md)
- [Document Processing Pipeline](docs/document-processing-pipeline.md)
- [API Reference](docs/api-reference.md)
- [Security and Data Handling](docs/security-and-data-handling.md)

## Setup & Run Instructions (PowerShell)

### 1. Backend

```powershell
cd backend
copy .env.example .env
uv venv --python 3.11 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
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
