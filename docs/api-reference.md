# API Reference (`/api/v1`)

- `GET /api/v1/health` — Service health metadata (`status`, `service`, `version`, `environment`, `timestamp`).
- `POST /api/v1/documents` — Multipart PDF upload (`file`, optional `document_type`), persists document, pages, and tables. Returns `201 Created`.
- `POST /api/v1/documents/process` — Stage 1 backward-compatible stateless PDF text extraction. Returns `200 OK`.
- `GET /api/v1/documents` — Paginated document list (`page`, `page_size`, `search`, `document_type`, `status`, `sort_by`, `sort_order`).
- `GET /api/v1/documents/{document_id}` — Document metadata and `extraction_summary` (without full text).
- `GET /api/v1/documents/{document_id}/status` — Processing status and page/table/warning counts.
- `GET /api/v1/documents/{document_id}/pages` — Paginated page metadata (`page`, `page_size`, `empty_only`).
- `GET /api/v1/documents/{document_id}/pages/{page_number}` — Individual page extracted text and metadata.
- `GET /api/v1/documents/{document_id}/tables` — Extracted tables (`page_number` optional filter).
- `DELETE /api/v1/documents/{document_id}` — Deletes private stored file and cascading database records.

## Error Codes
- `400`: Invalid UUID, invalid page number, non-PDF extension, empty file, invalid `%PDF-` signature, or encrypted PDF.
- `404`: Document or page not found.
- `413`: Upload exceeds `MAX_UPLOAD_SIZE_MB`.
- `422`: Corrupted/malformed PDF or request schema validation error.
- `500`: Storage or database operation failure (no stack traces or DPR content exposed).
