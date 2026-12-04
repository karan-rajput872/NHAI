"""PDF validation, bounded upload streaming, and page-level text extraction using PyMuPDF."""

from dataclasses import dataclass
from datetime import datetime, timezone
import gc
import os
from pathlib import Path
import tempfile
import time
from fastapi import UploadFile
import pymupdf

from app.document_processing.layout_analyzer import (
    PageLayoutAnalysis,
    analyze_page_layout,
    filter_repeated_headers_footers,
)
from app.document_processing.ocr_engine import OcrEngine
from app.schemas.document import DocumentProcessResponse, PageText

PDF_MAGIC_HEADER = b"%PDF-"
UPLOAD_CHUNK_SIZE_BYTES = 64 * 1024
ALLOWED_CONTENT_TYPES = {
    "application/pdf",
    "application/x-pdf",
    "application/octet-stream",
}


class InvalidFileError(ValueError):
    """Raised when an uploaded file fails type, size, or structure checks."""


class FileTooLargeError(InvalidFileError):
    """Raised when an uploaded file exceeds the configured size limit."""


class PDFProcessingError(RuntimeError):
    """Raised when PyMuPDF cannot extract text from a PDF."""


@dataclass
class ExtractedPageData:
    """Internal result for a single page extracted via PyMuPDF and optional OCR."""

    page_number: int
    extracted_text: str
    char_count: int
    is_empty_text: bool
    needs_ocr: bool
    extraction_status: str
    extraction_method: str
    error_message: str | None = None
    ocr_confidence: float | None = None
    ocr_applied: bool = False
    layout_metadata: dict | None = None


def normalize_content_type(content_type: str | None) -> str | None:
    """Normalize MIME type by stripping parameters (e.g. '; charset=utf-8') and lowercasing."""
    if not content_type:
        return None
    base_type = content_type.split(";", 1)[0].strip().lower()
    return base_type or None


def validate_filename_and_mime(
    filename: str | None,
    content_type: str | None,
) -> tuple[str, str]:
    """Validate and normalize upload filename and MIME content type."""
    raw_name = (filename or "").replace("\\", "/").strip()
    if "\x00" in raw_name:
        raise InvalidFileError("Uploaded filename contains invalid characters.")

    clean_name = Path(raw_name).name.strip()
    if not clean_name or clean_name in {".", ".."}:
        raise InvalidFileError("Uploaded file must have a valid filename.")

    if not clean_name.lower().endswith(".pdf"):
        raise InvalidFileError("Only PDF files (.pdf) are supported.")

    normalized_mime = normalize_content_type(content_type)
    if normalized_mime and normalized_mime not in ALLOWED_CONTENT_TYPES:
        raise InvalidFileError(
            f"Unsupported content type '{content_type}'. Expected application/pdf."
        )

    return clean_name, (normalized_mime or "application/pdf")


def safe_unlink(path: Path | None) -> None:
    """Remove a temporary file, retrying briefly after gc.collect() on Windows file locks."""
    if path is None or not path.exists():
        return
    for attempt in range(3):
        try:
            os.unlink(path)
            return
        except PermissionError:
            gc.collect()
            if attempt < 2:
                time.sleep(0.05)
        except OSError:
            return


def _format_size_limit_message(max_size_bytes: int) -> str:
    max_mb = max_size_bytes // (1024 * 1024)
    if max_mb >= 1:
        return f"File exceeds the maximum allowed size of {max_mb} MB."
    return f"File exceeds the maximum allowed size of {max_size_bytes} bytes."


def validate_upload_metadata(
    filename: str | None,
    content_type: str | None,
    file_bytes: bytes,
    max_size_bytes: int,
) -> str:
    """Validate filename, normalized MIME type, size, and PDF magic bytes."""
    clean_name, _ = validate_filename_and_mime(filename, content_type)

    if not file_bytes:
        raise InvalidFileError("Uploaded PDF file is empty.")

    if len(file_bytes) > max_size_bytes:
        raise FileTooLargeError(_format_size_limit_message(max_size_bytes))

    if not file_bytes.lstrip().startswith(PDF_MAGIC_HEADER):
        raise InvalidFileError("File content is not a valid PDF document.")

    return clean_name


async def stream_upload_to_temp_file(
    upload_file: UploadFile,
    temp_dir: Path,
    max_size_bytes: int,
) -> tuple[str, str, Path, int]:
    """Stream an UploadFile in bounded chunks to a temporary file, enforcing size and PDF signature."""
    clean_name, normalized_mime = validate_filename_and_mime(
        upload_file.filename,
        upload_file.content_type,
    )

    first_chunk = await upload_file.read(UPLOAD_CHUNK_SIZE_BYTES)
    if not first_chunk:
        raise InvalidFileError("Uploaded PDF file is empty.")

    total_bytes = len(first_chunk)
    if total_bytes > max_size_bytes:
        raise FileTooLargeError(_format_size_limit_message(max_size_bytes))

    header_sample = bytearray(first_chunk[:64])
    stripped_header = bytes(header_sample).lstrip()
    signature_checked = len(stripped_header) >= len(PDF_MAGIC_HEADER)
    if signature_checked and not stripped_header.startswith(PDF_MAGIC_HEADER):
        raise InvalidFileError("File content is not a valid PDF document.")

    temp_dir.mkdir(parents=True, exist_ok=True)
    temp_path: Path | None = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            suffix=".tmp",
            prefix="dpr_upload_",
            dir=temp_dir,
            delete=False,
        ) as tmp:
            temp_path = Path(tmp.name)
            tmp.write(first_chunk)

            while True:
                chunk = await upload_file.read(UPLOAD_CHUNK_SIZE_BYTES)
                if not chunk:
                    break

                total_bytes += len(chunk)
                if total_bytes > max_size_bytes:
                    raise FileTooLargeError(_format_size_limit_message(max_size_bytes))

                if not signature_checked and len(header_sample) < 64:
                    needed = 64 - len(header_sample)
                    header_sample.extend(chunk[:needed])
                    stripped = bytes(header_sample).lstrip()
                    if len(stripped) >= len(PDF_MAGIC_HEADER):
                        signature_checked = True
                        if not stripped.startswith(PDF_MAGIC_HEADER):
                            raise InvalidFileError(
                                "File content is not a valid PDF document."
                            )

                tmp.write(chunk)

        if not signature_checked:
            if not bytes(header_sample).lstrip().startswith(PDF_MAGIC_HEADER):
                raise InvalidFileError("File content is not a valid PDF document.")

        return clean_name, normalized_mime, temp_path, total_bytes
    except Exception:
        safe_unlink(temp_path)
        raise


def extract_pages_from_path(
    pdf_path: Path,
    safe_name: str,
    ocr_engine: OcrEngine | None = None,
    ocr_min_text_chars: int = 20,
) -> list[ExtractedPageData]:
    """Extract page-by-page layout-aware text from a PDF on disk, with OCR fallback for scanned pages."""
    pages: list[ExtractedPageData] = []
    layouts: list[PageLayoutAnalysis] = []
    try:
        with pymupdf.open(pdf_path) as doc:
            if doc.needs_pass:
                raise InvalidFileError(
                    "Encrypted or password-protected PDFs are not supported."
                )

            if doc.page_count == 0:
                raise InvalidFileError("PDF document contains no pages.")

            for index, page in enumerate(doc, start=1):
                try:
                    raw_text = page.get_text("text") or ""
                    cleaned_text = raw_text.strip()
                    layout = analyze_page_layout(page)
                    layouts.append(layout)

                    # Use column-ordered text when multi-column layout was confidently detected
                    effective_text = layout.ordered_text if layout.is_two_column and layout.ordered_text else cleaned_text
                    char_count = len(effective_text)
                    is_empty = char_count == 0
                    has_images = len(page.get_images(full=False)) > 0

                    page_meta: dict = {
                        "page_width": layout.page_width,
                        "page_height": layout.page_height,
                        "rotation": layout.rotation,
                        "is_two_column": layout.is_two_column,
                        "reading_order_uncertain": layout.reading_order_uncertain,
                        "ordered_text": layout.ordered_text,
                        "blocks": [b.to_dict() for b in layout.blocks],
                        "image_regions": layout.image_regions,
                        "layout_warnings": list(layout.warnings),
                    }

                    # Only attempt OCR when embedded text is below threshold and page has raster images.
                    should_run_ocr = (
                        ocr_engine is not None
                        and has_images
                        and char_count < ocr_min_text_chars
                    )

                    if should_run_ocr and ocr_engine is not None:
                        ocr_res = ocr_engine.ocr_page(page)
                        if ocr_res.status == "completed" and ocr_res.text:
                            page_meta["ocr_confidence"] = ocr_res.mean_confidence
                            page_meta["ocr_language"] = ocr_res.language_used
                            pages.append(
                                ExtractedPageData(
                                    page_number=index,
                                    extracted_text=ocr_res.text,
                                    char_count=ocr_res.char_count,
                                    is_empty_text=False,
                                    needs_ocr=False,
                                    extraction_status="completed",
                                    extraction_method=ocr_res.extraction_method,
                                    ocr_confidence=ocr_res.mean_confidence,
                                    ocr_applied=True,
                                    layout_metadata=page_meta,
                                )
                            )
                            continue

                        if ocr_res.status == "empty":
                            page_meta["ocr_confidence"] = ocr_res.mean_confidence
                            pages.append(
                                ExtractedPageData(
                                    page_number=index,
                                    extracted_text=effective_text,
                                    char_count=char_count,
                                    is_empty_text=is_empty,
                                    needs_ocr=True,
                                    extraction_status="empty" if is_empty else "completed",
                                    extraction_method=ocr_res.extraction_method,
                                    ocr_confidence=ocr_res.mean_confidence,
                                    ocr_applied=True,
                                    layout_metadata=page_meta,
                                )
                            )
                            continue

                        pages.append(
                            ExtractedPageData(
                                page_number=index,
                                extracted_text=effective_text,
                                char_count=char_count,
                                is_empty_text=is_empty,
                                needs_ocr=True,
                                extraction_status=(
                                    "failed"
                                    if (ocr_res.status == "failed" and is_empty)
                                    else ("empty" if is_empty else "completed")
                                ),
                                extraction_method="pymupdf",
                                error_message=ocr_res.error_message,
                                ocr_applied=False,
                                layout_metadata=page_meta,
                            )
                        )
                        continue

                    if not is_empty and layout.image_regions:
                        page_meta["mixed_page_with_large_images"] = True
                        ocr_regions_out: list[dict] = []
                        if ocr_engine is not None and hasattr(ocr_engine, "ocr_region"):
                            for reg in layout.image_regions:
                                if float(reg.get("area_ratio", 0)) < 0.10:
                                    continue
                                reg_res = ocr_engine.ocr_region(page, reg["bbox"])
                                if reg_res.status == "completed" and reg_res.text:
                                    ocr_regions_out.append(
                                        {
                                            "bbox": reg["bbox"],
                                            "text": reg_res.text,
                                            "confidence": reg_res.mean_confidence,
                                            "method": reg_res.extraction_method,
                                        }
                                    )
                                elif reg_res.status in {"unavailable", "failed"}:
                                    page_meta["layout_warnings"].append(
                                        f"Mixed-page image region OCR {reg_res.status}: {reg_res.error_message or 'check manually'}."
                                    )
                        page_meta["ocr_regions"] = ocr_regions_out
                        page_meta["layout_warnings"].append(
                            f"Mixed page contains {len(layout.image_regions)} large image region(s) alongside digital text."
                        )

                    needs_ocr = is_empty and has_images
                    status = "empty" if is_empty else "completed"

                    pages.append(
                        ExtractedPageData(
                            page_number=index,
                            extracted_text=effective_text,
                            char_count=char_count,
                            is_empty_text=is_empty,
                            needs_ocr=needs_ocr,
                            extraction_status=status,
                            extraction_method="pymupdf",
                            layout_metadata=page_meta,
                        )
                    )
                except Exception:
                    layouts.append(PageLayoutAnalysis(ordered_text=""))
                    pages.append(
                        ExtractedPageData(
                            page_number=index,
                            extracted_text="",
                            char_count=0,
                            is_empty_text=True,
                            needs_ocr=False,
                            extraction_status="failed",
                            extraction_method="pymupdf",
                            error_message=f"Text extraction failed on page {index}.",
                        )
                    )

        # Cross-page repeated header/footer detection (non-destructive: stores filtered_body_text in layout_metadata)
        if layouts and len(layouts) == len(pages):
            filtered_texts, excluded_list = filter_repeated_headers_footers(layouts)
            for pg, filt_txt, excl in zip(pages, filtered_texts, excluded_list):
                if pg.layout_metadata is not None and not pg.ocr_applied:
                    pg.layout_metadata["filtered_body_text"] = filt_txt
                    pg.layout_metadata["headers_footers_filtered"] = excl
        return pages
    except InvalidFileError:
        raise
    except (pymupdf.FileDataError, RuntimeError, ValueError) as exc:
        raise PDFProcessingError(
            f"Unable to read PDF '{safe_name}'. The file may be corrupted or malformed."
        ) from exc


def extract_pdf_text_from_path(
    pdf_path: Path,
    safe_name: str,
    file_size_bytes: int,
    ocr_engine: OcrEngine | None = None,
    ocr_min_text_chars: int = 20,
) -> DocumentProcessResponse:
    """Extract Stage 1 DocumentProcessResponse from a validated PDF path."""
    extracted_pages = extract_pages_from_path(
        pdf_path,
        safe_name,
        ocr_engine=ocr_engine,
        ocr_min_text_chars=ocr_min_text_chars,
    )
    pages = [
        PageText(
            page_number=p.page_number,
            text=p.extracted_text,
            char_count=p.char_count,
        )
        for p in extracted_pages
    ]
    total_chars = sum(p.char_count for p in pages)
    return DocumentProcessResponse(
        document_name=safe_name,
        file_size_bytes=file_size_bytes,
        page_count=len(pages),
        total_characters=total_chars,
        pages=pages,
        processed_at=datetime.now(timezone.utc).isoformat(),
    )


def extract_pdf_text(
    filename: str | None,
    content_type: str | None,
    file_bytes: bytes,
    max_size_bytes: int,
    temp_dir: Path,
) -> DocumentProcessResponse:
    """Stage 1 compatible helper: extract page text via temporary file and clean up."""
    safe_name = validate_upload_metadata(
        filename=filename,
        content_type=content_type,
        file_bytes=file_bytes,
        max_size_bytes=max_size_bytes,
    )

    temp_dir.mkdir(parents=True, exist_ok=True)
    temp_path: Path | None = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            suffix=".pdf",
            prefix="dpr_upload_",
            dir=temp_dir,
            delete=False,
        ) as tmp:
            tmp.write(file_bytes)
            temp_path = Path(tmp.name)

        return extract_pdf_text_from_path(temp_path, safe_name, len(file_bytes))
    finally:
        if temp_path is not None and temp_path.exists():
            try:
                os.unlink(temp_path)
            except OSError:
                pass
