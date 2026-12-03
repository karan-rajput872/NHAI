# Database Schema

SQLite database managed via SQLAlchemy 2.x (`backend/app/core/database.py`), with `PRAGMA foreign_keys=ON` enabled on every connection.

## Tables

### `documents`
- `id` (`VARCHAR(36)`, PK): UUID identifier.
- `original_filename` (`VARCHAR(255)`, indexed, non-unique): Sanitized upload filename.
- `storage_filename` (`VARCHAR(255)`, unique): Internal `<uuid>.pdf` filename.
- `document_type` (`VARCHAR(32)`, indexed): `report`, `schedule`, `drawing`, `boq`, `estimate`, `other`.
- `file_size_bytes` (`INTEGER`): Size in bytes.
- `mime_type` (`VARCHAR(128)`): Validated MIME type.
- `page_count`, `total_characters`, `table_count`, `warning_count` (`INTEGER`).
- `status` (`VARCHAR(32)`, indexed): `uploaded`, `processing`, `completed`, `completed_with_warnings`, `failed`.
- `extraction_method` (`VARCHAR(64)`): `pymupdf+pdfplumber`.
- `extraction_summary` (`JSON`): Page/table/warning summary.
- `error_message` (`TEXT`, nullable).
- `uploaded_at`, `processed_at`, `created_at`, `updated_at` (`DATETIME`).

### `document_pages`
- `id` (`VARCHAR(36)`, PK)
- `document_id` (`VARCHAR(36)`, FK → `documents.id` `ON DELETE CASCADE`, indexed)
- `page_number` (`INTEGER`, unique per `document_id`)
- `extracted_text` (`TEXT`), `char_count` (`INTEGER`)
- `is_empty_text` (`BOOLEAN`), `needs_ocr` (`BOOLEAN`)
- `extraction_status` (`VARCHAR(32)`), `extraction_method` (`VARCHAR(64)`)
- `extracted_at` (`DATETIME`), `error_message` (`TEXT`, nullable)

### `document_tables`
- `id` (`VARCHAR(36)`, PK)
- `document_id` (`VARCHAR(36)`, FK → `documents.id` `ON DELETE CASCADE`, indexed)
- `page_number` (`INTEGER`), `table_index` (`INTEGER`, unique per `(document_id, page_number)`)
- `row_count` (`INTEGER`), `column_count` (`INTEGER`)
- `table_data` (`JSON`): `{"raw_rows": [[...]], "normalized_rows": [[...]]}`
- `extraction_status` (`VARCHAR(32)`), `extraction_method` (`VARCHAR(64)`)
- `extracted_at` (`DATETIME`), `error_message` (`TEXT`, nullable)
