# PDF Extraction & OCR Audit
PyMuPDF + pdfplumber text and table extraction with page-level provenance (`DocumentPageRecord`, `DocumentTableRecord`, `ExtractedEntityRecord`) are verified locally. Real Tesseract OCR is skipped locally (Tesseract binary absent) and `backend/Dockerfile` omits `tesseract-ocr`; scanned pages are flagged `potentially_scanned_pages` (`needs_ocr`).
