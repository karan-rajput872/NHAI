# Phase L — Document Storage & Persistence Audit

## 1. Implemented Storage Controls
- **Bounded Streaming & Size Limit:** `MAX_UPLOAD_SIZE_MB=25` enforced during streaming (`stream_upload_to_temp_file`).
- **Validation:** PDF magic-byte validation (`%PDF-`) and encrypted PDF rejection.
- **Containment & Atomicity:** UUID-based internal filenames (`generate_storage_filename`), path-traversal containment (`resolve_safe_storage_path`), atomic `os.replace`, and durable pre-operation quarantine journal (`storage_journal.py`).
- **Audit & Retention:** `StorageCleanupAuditRecord` and `StorageQuarantineItemRecord` track quarantine/restore/purge actions.

## 2. Hosting Storage Reality on Render
- **Current Configuration:** Render Free Web Service uses an ephemeral container filesystem unless a **Render Persistent Disk** (paid plan) or external object-storage adapter is mounted at `UPLOAD_STORAGE_DIR`.
- **Honest Readiness Reporting:** `GET /api/v1/health/ready` and `GET /api/v1/admin/diagnostics` report `persistent_storage_configured: false` and emit an explicit warning whenever `UPLOAD_STORAGE_DIR` is relative.
- **Frontend Representation:** `OverviewPage.tsx` no longer labels the whole app as `"Temporary Session (In-Memory)"` when signed in; persistent project/document metadata lives in PostgreSQL, while durable binary file retention across Render restarts requires a Persistent Disk or object storage.

## 3. OCR Runtime Status
- `backend/Dockerfile` does **not** install the `tesseract-ocr` system binary. `TesseractOcrEngine.check_availability()` reports `available: false`, and `/api/v1/health/ready` / `/api/v1/admin/diagnostics` report `ocr: unavailable`. Ordinary digital PDF text extraction (`PyMuPDF` / `pdfplumber`) remains operational.
