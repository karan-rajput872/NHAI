# DPR Intelligence — PDF OCR Pipeline Implementation

## 1. Architecture Overview

DPR Intelligence integrates page-level OCR into its existing PyMuPDF ingestion pipeline (`backend/app/document_processing/`) without changing database schemas or breaking digital PDF extraction:

1. **Page Text Inspection (`pdf_processor.py`):** Each PDF page is inspected with `page.get_text("text")`.
2. **Selective OCR Trigger:** If a page's embedded text is below `OCR_MIN_TEXT_CHARS` (default `20`) **and** the page contains raster images (`page.get_images(full=False)`), `extract_pages_from_path()` invokes the configured `OcrEngine`.
3. **OCR Abstraction (`ocr_engine.py`):** `TesseractOcrEngine` renders the single page via PyMuPDF (`page.get_pixmap(dpi=...)`), converts it to grayscale Pillow `Image`, attempts Tesseract OSD orientation correction (`image_to_osd`), runs `pytesseract.image_to_data` + `image_to_string`, and closes/releases all image buffers immediately in a `finally` block.
4. **Stage 3 Integration (`extraction_service.py`):** Recognized OCR text is persisted in `DocumentPageRecord.extracted_text` with `extraction_method="pymupdf+tesseract"` and `needs_ocr=False`, making it automatically available to Stage 3 entity extraction (`extract_entities_from_page_text`) with full page provenance.

---

## 2. Dependencies

- Python packages (`backend/requirements.txt`):
  - `pymupdf>=1.24.0`
  - `pdfplumber>=0.11.0`
  - `pytesseract>=0.3.13`
  - `Pillow>=10.0.0`
- External OS binary:
  - **Tesseract OCR** (`tesseract.exe` on Windows / `tesseract` on Linux/macOS). Installing `pytesseract` alone does **not** install the Tesseract engine.

---

## 3. Configuration Variables (`backend/app/core/config.py`)

| Variable | Default | Description |
| :--- | :--- | :--- |
| `OCR_ENABLED` | `true` | Enable or disable page-level OCR fallback |
| `TESSERACT_CMD` | `""` | Optional explicit path to `tesseract.exe` (falls back to `PATH` and standard Windows install folders) |
| `OCR_LANGUAGES` | `eng` | Tesseract language expression (e.g. `eng`, `eng+hin`) |
| `OCR_DPI` | `200` | Rendering DPI for PyMuPDF rasterization (`72`–`400`) |
| `OCR_TIMEOUT_SECONDS` | `30` | Per-page Tesseract execution timeout (`1`–`300`) |
| `OCR_MIN_TEXT_CHARS` | `20` | Minimum embedded text characters before skipping OCR |

---

## 4. Windows Installation Instructions (Local Verification)

1. Install Tesseract OCR (requires UAC elevation):
   ```powershell
   winget install --id UB-Mannheim.TesseractOCR --exact
   ```
   Or download the Windows installer from UB-Mannheim Tesseract releases and install to `C:\Program Files\Tesseract-OCR\`.
2. Optional Hindi support: during installation (or by copying `hin.traineddata` into `C:\Program Files\Tesseract-OCR\tessdata\`), include the `hin` language pack and set `OCR_LANGUAGES=eng+hin`.
3. Verify installation:
   ```powershell
   "C:\Program Files\Tesseract-OCR\tesseract.exe" --version
   "C:\Program Files\Tesseract-OCR\tesseract.exe" --list-langs
   ```
4. If `tesseract` is not on `PATH`, set `TESSERACT_CMD` in `backend/.env` (never commit machine-specific paths).

---

## 5. Page Processing Behaviour & Confidence

- **Digital PDFs:** Pages with usable embedded text (`>= OCR_MIN_TEXT_CHARS`) skip OCR completely and keep `extraction_method="pymupdf"`.
- **Image-only / Scanned Pages:** Processed via `TesseractOcrEngine` inside FastAPI's `run_in_threadpool`; recognized pages receive `extraction_method="pymupdf+tesseract"` and `needs_ocr=False`.
- **Mixed Text + Image Pages:** Pages that already have usable embedded text (`>= OCR_MIN_TEXT_CHARS`) alongside images do **not** append OCR text automatically, avoiding duplicate or corrupted extraction. Selective image-region OCR is not implemented.
- **Rotated Pages:** PyMuPDF `get_pixmap` applies PDF `/Rotate` metadata, and `_auto_orient_with_osd()` attempts Tesseract OSD correction for rotated raster scans.
- **Confidence:** `OcrPageResult.mean_confidence` records the mean non-negative word confidence (`0.0–1.0`) reported by Tesseract TSV data; it is **not** an independently calibrated engineering accuracy score.

---

## 6. Failure Handling & Known Limitations

- **Missing Binary / Language Pack:** `check_availability()` returns a controlled `unavailable` result; digital PDF ingestion continues normally, and scanned pages remain flagged `needs_ocr=True` with `extraction_status="empty"`.
- **Per-Page Isolation:** OCR exceptions/timeouts on one page are caught and recorded on that page without destroying other pages.
- **Limitations:**
  - `pdfplumber` only extracts vector tables; tables embedded inside scanned images are recognized as plain page text rather than structured `DocumentTableRecord` rows.
  - Hindi (`hin`) OCR requires the `hin.traineddata` pack to be installed locally.
  - Real Tesseract OCR could not be executed in this automated environment because `winget` installation stalled awaiting Windows UAC elevation.

---

## 7. Running OCR Tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest tests/test_ocr.py -v
.\.venv\Scripts\python.exe -m pytest -v
```

- **Section A (`test_ocr.py`):** Mocked OCR unit tests run in any environment.
- **Section B (`test_ocr.py`):** Real Tesseract integration test (`test_real_tesseract_ocr_scanned_rotated_table_and_stage3`) automatically runs when `tesseract` and `eng` are available, and skips explicitly when the OS binary is absent.
