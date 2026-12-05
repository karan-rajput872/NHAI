# Phase L — Document Lifecycle E2E Report
- **Verified in `backend/tests/test_phase_l_e2e.py` & `test_documents_stage2.py`:**
  - `POST /api/v1/documents` rejects non-PDF `.exe` magic bytes with `400`.
  - `POST /api/v1/documents` accepts synthetic PDF with `project_id` and `document_type="report"`, returning `201`.
  - `GET /api/v1/projects/{id}/documents` returns persisted document metadata (`403` for non-member).
- **Frontend:** `documentService.ts` maps `DprVolumeType` (`main_report` -> `report`, `survey_investigation`/`annexure` -> `other`) to backend `DocumentType`.
- **Limitation:** Durable binary persistence on Render requires mounting a Persistent Disk (`UPLOAD_STORAGE_DIR`).
