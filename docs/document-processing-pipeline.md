# Document Processing Pipeline

Implemented synchronously in `backend/app/services/document_service.py` (`ingest_and_process_document`) for the hackathon prototype:

1. **Validate Upload**: Checks sanitized filename, `.pdf` extension, allowed MIME type, non-empty size, `<= MAX_UPLOAD_SIZE_MB` (25 MB default), and `%PDF-` magic header.
2. **Store Privately**: Generates a UUID (`document_id`) and writes bytes atomically to `backend/data/uploads/<document_id>.pdf`.
3. **Extract Page Text (PyMuPDF)**: Opens PDF with `pymupdf`, rejects encrypted or 0-page PDFs, extracts 1-based page text, flags empty pages, and sets `needs_ocr=True` when an empty page contains embedded images. Per-page text errors are recorded on that page without aborting other pages.
4. **Extract Tables (pdfplumber)**: Inspects every page, extracts all detectable tables, assigns 1-based `table_index` per page, preserves `raw_rows` and whitespace-normalized `normalized_rows` (without altering numbers, units, or chainage), and records per-page warnings on errors without discarding page text.
5. **Persist Atomically**: Inserts `DocumentRecord`, `DocumentPageRecord`s, and `DocumentTableRecord`s in one SQLAlchemy transaction. On failure, rolls back the DB transaction and deletes the stored file so no orphaned files remain.
6. **Status Assignment**: Sets `completed` if no warnings occurred, or `completed_with_warnings` if any page failed text/table extraction or flagged `needs_ocr`.
