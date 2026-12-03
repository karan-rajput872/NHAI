# Stage 6: Downloadable Engineering Review Reports (PDF, DOCX & Excel)

**Project:** DPR Intelligence — NHAI Innovation Hackathon 8.0  
**Scope:** Read-only generation of evidence-backed PDF, DOCX, and Excel engineering review reports from persisted Stage 2–5 records.

---

## 1. Architecture
Located in `backend/app/reports/`:
- `assembler.py`: `assemble_report_payload()` reads persisted `DocumentRecord`, `ValidationResultRecord`, `ReviewObservationRecord`, and `ObservationEvidenceRecord` rows into `ReportPayload` without mutating database state or re-running extraction/validation.
- `pdf_renderer.py`: ReportLab PDF generator (`render_pdf_report`) with Unicode TTF font registration (`Arial` / `DejaVuSans` fallback to `Helvetica`), wrapped `Paragraph` tables, and `Page X of Y` footers.
- `docx_renderer.py`: `python-docx` editable Word generator (`render_docx_report`) with structured headings, metadata/summary tables, observation details, and evidence tables.
- `excel_renderer.py`: `openpyxl` 4-worksheet generator (`Summary`, `Validation_Results`, `Observations`, `Evidence_Register`) with frozen headers, auto-filters, wrapped text, readable column widths, and `sanitize_excel_cell()` formula-injection neutralization.
- `report_service.py`: Dispatches rendering and sanitizes `Content-Disposition` filenames.
- `api/routes/reports.py`: Exposes download endpoints offloaded via `run_in_threadpool`.

## 2. Dependencies Added
Added to `backend/requirements.txt` and installed in `backend/.venv`:
- `reportlab>=4.2.0` (`5.1.3`)
- `python-docx>=1.1.2` (`1.2.0`)
- `openpyxl>=3.1.5` (`3.1.5`)

## 3. API Specifications
- `GET /api/v1/documents/{document_id}/reports/pdf` (`application/pdf`)
- `GET /api/v1/documents/{document_id}/reports/docx` (`application/vnd.openxmlformats-officedocument.wordprocessingml.document`)
- `GET /api/v1/documents/{document_id}/reports/excel` (`application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`)

Optional query parameters supported on all three endpoints:
- `severity` (`CRITICAL`, `MAJOR`, `MINOR`, `ADVISORY`)
- `observation_status` (`PENDING_REVIEW`, `ACCEPTED`, `REJECTED`, `NEEDS_CLARIFICATION`, `RESOLVED`)
- `observation_category` (string)

## 4. Security & Data-Integrity Controls
- **Read-Only Assembly:** Report generation never triggers validation/observation re-runs and never modifies database rows.
- **Excel Formula Injection:** Any string cell starting with `=`, `+`, `-`, `@`, `\t`, or `\r` (including after leading whitespace) is prefixed with `'` while numeric counts/confidences remain native numbers.
- **Header Sanitization:** `sanitize_download_stem` strips unsafe characters from `Content-Disposition` filenames.
- **No Fabricated Data:** Missing evidence is explicitly labeled `missing_evidence`; `reviewed_by` is omitted because authentication is not implemented.
