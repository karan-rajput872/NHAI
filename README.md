# DPR Intelligence — NHAI Innovation Hackathon 8.0

AI-assisted highway Detailed Project Report (DPR) validation system.

This repository currently implements the **initial engineering foundation**:
- FastAPI backend with environment-based configuration, health check, and PDF text extraction via PyMuPDF.
- React + TypeScript + Vite + Tailwind CSS engineering review frontend with sidebar navigation, PDF upload, processing status, page-referenced text inspection, and a validation results placeholder.

## Repository Structure

```text
.
├── backend/
│   ├── app/
│   │   ├── api/routes/          # Health and document-processing endpoints
│   │   ├── core/                # Settings & configuration
│   │   ├── document_processing/ # PDF validation and PyMuPDF text extraction
│   │   ├── extraction/          # Highway entity extraction (upcoming)
│   │   ├── validation/          # Cross-document validation rules (upcoming)
│   │   ├── evidence/            # Evidence & page citation linking (upcoming)
│   │   ├── reports/             # Structured review reports (upcoming)
│   │   └── models/              # Pydantic schemas
│   ├── tests/                   # Pytest test suite
│   ├── .env.example
│   ├── pytest.ini
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/          # Sidebar, UploadSection, ProcessingStatus, ValidationPlaceholder
│   │   ├── services/            # Backend API client
│   │   └── types/               # TypeScript interfaces
│   ├── .env.example
│   ├── package.json
│   └── vite.config.ts
├── docs/
├── sample_outputs/
├── .gitignore
└── README.md
```

## Setup & Run Instructions

### 1. Backend (FastAPI)

```powershell
cd backend
copy .env.example .env
uv venv --python 3.11 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- Health check: `GET http://127.0.0.1:8000/api/v1/health`
- PDF processing: `POST http://127.0.0.1:8000/api/v1/documents/process`

Run backend tests:

```powershell
cd backend
.venv\Scripts\python.exe -m pytest -v
```

### 2. Frontend (React + Vite + TypeScript)

```powershell
cd frontend
copy .env.example .env
npm install
npm run dev
```

Open `http://localhost:5173` in your browser.

Build frontend for production verification:

```powershell
cd frontend
npm run build
```
