# Security and Data Handling

- **Private Storage**: Uploaded PDFs are stored in `backend/data/uploads/` and are never mounted as static files.
- **UUID Internal Filenames**: User-supplied filenames are sanitized (`Path.name`) for display metadata only; disk paths always use `<uuid>.pdf`.
- **Path Traversal & Overwrite Protection**: `resolve_safe_storage_path` enforces that resolved paths stay strictly inside `storage_dir`, and `save_upload_bytes` uses atomic temp-file replacement while refusing to overwrite existing files.
- **Deletion Consistency**: `delete_document` deletes the stored file first and aborts database deletion if disk removal fails, preserving recovery metadata.
- **Confidentiality**: Uploaded DPRs are processed locally via PyMuPDF and `pdfplumber`; no document content is sent to external AI APIs or logged in error responses.
- **Git Hygiene**: `.gitignore` excludes `.env`, `backend/data/`, `*.db`, `*.sqlite*`, `.tmp_uploads/`, and `*.log`.
