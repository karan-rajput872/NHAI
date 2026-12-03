# Stage 2 Implementation Overview

Stage 2 upgrades **DPR Intelligence** from a stateless PDF text-extraction prototype into a persistent DPR document-management and extraction platform.

## Architecture Summary

- **Database**: SQLAlchemy 2.x + SQLite (`sqlite:///./data/dpr_intelligence.db` by default) with `PRAGMA foreign_keys=ON` and cascading parent-child relationships (`documents` → `document_pages`, `document_tables`).
- **Private Storage**: Uploaded PDFs are stored under `backend/data/uploads/` using UUID-based filenames (`<uuid>.pdf`), never exposed via static file serving.
- **Text Extraction**: PyMuPDF (`pymupdf`) extracts 1-based page text, character counts, empty-page flags, and `needs_ocr` indicators for image-only pages without claiming OCR was run.
- **Table Extraction**: `pdfplumber` detects and extracts page-level tables, preserving raw cell values alongside whitespace-normalized cells in JSON (`raw_rows` and `normalized_rows`).
- **Frontend**: React + TypeScript + Vite + Tailwind CSS extended with Document Category upload, persistent Document Library (search, category/status filters, pagination, delete confirmation), Document Detail View, Page Text Viewer, and structured HTML Table Viewer.
