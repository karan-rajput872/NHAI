# Resumable Project State (`docs/`)
See root [RESUMABLE_PROJECT_STATE.md](file:///c:/Users/KIIT/OneDrive/Documents/DPR-Intelligence/RESUMABLE_PROJECT_STATE.md) and [DEPLOYMENT_VERIFICATION_REPORT.md](file:///c:/Users/KIIT/OneDrive/Documents/DPR-Intelligence/docs/DEPLOYMENT_VERIFICATION_REPORT.md).
- Local Backend: `$env:DATABASE_URL="sqlite:///./data/dpr_local_demo.db"; $env:DOCUMENT_STORAGE_BACKEND="local"; .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000`
- Local Frontend: `cd frontend; npm run dev`
