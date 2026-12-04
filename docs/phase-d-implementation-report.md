# Phase D Implementation Report — Real DPR Extraction Robustness, Provenance & Confidence-Aware Validation

## 1. Overview
Phase D (Gates D2–D7) hardens the **DPR Intelligence** backend PDF ingestion, layout analysis, table extraction, OCR processing, structured entity extraction, and confidence-aware deterministic validation pipeline for realistic, multi-page engineering Detailed Project Reports (DPRs), while preserving full backward compatibility with Stages 1–6, P0, P1, Phase B, and Phase C.

---

## 2. Implemented Capabilities by Gate

### Gate D2 — Layout-Aware PDF Extraction
- **Layout Analyzer (`backend/app/document_processing/layout_analyzer.py`):**
  - Extracts ordered text blocks (`TextBlockInfo`) with PDF bounding boxes, detects two-column page layouts (`is_two_column`) and reorders blocks into column-major reading order, detects rotated/empty pages and large embedded image regions (`area_ratio >= 0.10`), and produces `PageLayoutAnalysis`.
  - Implements cross-page repeated running header/footer filtering (`filter_repeated_headers_footers`) while preserving protected engineering parameters (e.g., chainage, carriageway width, design speed, DBM/BC thickness, cost) and keeping the original raw `extracted_text` intact.
- **Persistence & Additive Migration (`backend/app/models/page.py`, `backend/app/core/database.py`):**
  - Added nullable `layout_metadata` (`JSON`) column to `document_pages` and idempotent additive migration (`ALTER TABLE document_pages ADD COLUMN layout_metadata JSON`) in `init_db()`.
- **Pipeline Integration (`backend/app/document_processing/pdf_processor.py`, `backend/app/services/document_service.py`, `backend/app/services/extraction_service.py`):**
  - Stores `layout_metadata` (including `filtered_body_text`, `is_two_column`, `image_regions`, `layout_warnings`, and `ocr_regions`) on `DocumentPageRecord`, and feeds `filtered_body_text` to Stage 3 text extraction.

### Gate D3 — Advanced Engineering Table Extraction & Stitching
- **PDF Table Detection (`backend/app/document_processing/table_extractor.py`, `backend/app/services/document_service.py`):**
  - Uses PyMuPDF `find_tables()` with bounding boxes (`bbox`) and conservative `pdfplumber_borderless` text-strategy fallback for borderless engineering tables, persisting `bbox` and `extraction_strategy` inside `table_data`.
- **Header Normalization, Merged Cells & Multi-Page Stitching (`backend/app/extraction/table_extractor.py`):**
  - `detect_table_headers` skips leading caption rows and merges 2-row split headers/units.
  - Forward-fills merged cells, suppresses repeated continuation headers via `_is_repeated_header_row`, supports hybrid BOQ + Cost tables without early return, and stitches related consecutive multi-page tables via `extract_entities_from_tables`, assigning a shared `logical_table_id` while preserving each row's exact `page_number`, `source_table_id`, and `source_row_index`.

### Gate D4 — OCR Robustness & Mixed-Page Region OCR
- **Contrast Preprocessing & Region OCR (`backend/app/document_processing/ocr_engine.py`):**
  - Added `OcrSettings.preprocess_contrast = True` with deterministic `ImageOps.autocontrast` preprocessing before Tesseract execution.
  - Added `TesseractOcrEngine.ocr_region(page, bbox)` and `_ocr_clip(page, clip_rect)` for clipped region rendering and OCR.
- **Mixed-Page Handling (`backend/app/document_processing/pdf_processor.py`):**
  - On pages containing both native digital text and large image regions (`area_ratio >= 0.10`), runs region-level OCR on the image bounding boxes without duplicating native digital text, storing results in `layout_metadata["ocr_regions"]`.

### Gate D5 — Engineering Entity Extraction, Provenance & OCR Confidence Propagation
- **Split-Line & Context-Aware Extraction (`backend/app/extraction/text_extractor.py`):**
  - `_join_split_continuations` joins split-line labels and detached units across consecutive lines.
  - Tracks `section_context` across pages, prevents structure-to-chainage bleed across unrelated structures, and marks ambiguous multi-chainage matches cleanly.
- **OCR Provenance Propagation (`backend/app/services/extraction_service.py`):**
  - Propagates `ocr_derived = True` and `ocr_confidence` for full-page OCR (`pymupdf+tesseract`) and mixed-page `layout_metadata["ocr_regions"]` (`ocr_region_text` with `ocr_bbox`), capping entity `confidence` by OCR confidence.

### Gate D6 — Confidence-Aware Deterministic Validation
- **Confidence Policy (`backend/app/validation/confidence_policy.py`):**
  - `assess_finding_confidence(...)` evaluates supporting entity reliability (`extraction_status` not in `{"ambiguous", "partial", "needs_ocr", "error"}` and `confidence >= min_entity_confidence`, default `0.65` in `backend/app/core/config.py`).
  - Downgrades `FAIL` to `REVIEW_REQUIRED` with `LOW_CONFIDENCE_OR_UNCERTAIN_EXTRACTION` when `CONSISTENCY` rules lack at least 2 independent reliable entities or single-entity rules lack 1 reliable entity.
  - Preserves definitive `FAIL` when at least 2 independent reliable entities confirm a `CONSISTENCY` discrepancy even if an additional uncertain entity is present.
- **Trace & Report Integration (`backend/app/validation/base.py`, `backend/app/validation/registry.py`, `backend/app/validation/validation_service.py`):**
  - Persists `confidence_assessment` inside `evaluation_trace` on `ValidationResultRecord` and surfaces `REVIEW_REQUIRED` / `LOW_CONFIDENCE_OR_UNCERTAIN_EXTRACTION` and downgrade explanations in PDF, DOCX, and Excel reports.

---

## 3. Bounding-Box Coordinate Conventions
All bounding boxes (`bbox`) stored in `layout_metadata`, `table_data`, and entity `attributes["ocr_bbox"]` use standard PDF user-space coordinates `[x0, y0, x1, y1]` in points (1/72 inch) with origin at the top-left of the unrotated page as returned by PyMuPDF (`pymupdf`) and `pdfplumber`:
- `x0`: left edge (`0 <= x0 < x1 <= page_width`)
- `y0`: top edge (`0 <= y0 < y1 <= page_height`)
- `x1`: right edge
- `y1`: bottom edge

---

## 4. Known Limitations & Tesseract Setup (Windows)
- **Tesseract Binary Availability:** The host development environment does not have `tesseract.exe` installed, so live Tesseract execution (`test_real_tesseract_ocr_scanned_rotated_table_and_stage3`) is skipped while all mocked full-page and mixed-page OCR integration tests pass.
- **Installing Tesseract on Windows:**
  1. Download and install Tesseract OCR for Windows (e.g., UB Mannheim installer) to `C:\Program Files\Tesseract-OCR\tesseract.exe`.
  2. Add `C:\Program Files\Tesseract-OCR` to `PATH` or set `OCR_TESSERACT_CMD="C:\Program Files\Tesseract-OCR\tesseract.exe"` in `backend/.env`.
  3. Ensure the `eng` language pack (`tessdata/eng.traineddata`) is present.

---

## 5. Verification & Regression Results
Executed after the final edit:
- **Command:** `cd backend; .\.venv\Scripts\python.exe -m pytest -v`
- **Result:** `77 passed, 1 skipped, 2 warnings in 40.86s`
  - Skipped: `tests/test_ocr.py::test_real_tesseract_ocr_scanned_rotated_table_and_stage3` (external `tesseract.exe` binary unavailable on host).
  - Phase D test suites included:
    - `tests/test_phase_d_layout.py` (3 passed)
    - `tests/test_phase_d_tables.py` (3 passed)
    - `tests/test_ocr.py` (8 passed, 1 skipped)
    - `tests/test_phase_d_entities.py` (2 passed)
    - `tests/test_phase_d_confidence.py` (5 passed)
    - `tests/test_phase_d_e2e.py` (2 passed, covering full multi-page DPR lifecycle and idempotent pre-Phase-D SQLite additive migration)
