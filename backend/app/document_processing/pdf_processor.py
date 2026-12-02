"""PDF validation and text extraction using PyMuPDF."""

from datetime import datetime, timezone
from pathlib import Path
import os
import tempfile
import fitz  # PyMuPDF

from app.models.document import DocumentProcessResponse, PageText

PDF_MAGIC_HEADER = b"%PDF-"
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


def validate_upload_metadata(
    filename: str | None,
    content_type: str | None,
    file_bytes: bytes,
    max_size_bytes: int,
) -> str:
    """Validate filename, MIME type, size, and PDF magic bytes."""
    clean_name = Path(filename or "").name.strip()
    if not clean_name:
        raise InvalidFileError("Uploaded file must have a valid filename.")

    if not clean_name.lower().endswith(".pdf"):
        raise InvalidFileError("Only PDF files (.pdf) are supported.")

    if content_type and content_type.lower() not in ALLOWED_CONTENT_TYPES:
        raise InvalidFileError(
            f"Unsupported content type '{content_type}'. Expected application/pdf."
        )

    if not file_bytes:
        raise InvalidFileError("Uploaded PDF file is empty.")

    if len(file_bytes) > max_size_bytes:
        max_mb = max_size_bytes // (1024 * 1024)
        raise FileTooLargeError(
            f"File exceeds the maximum allowed size of {max_mb} MB."
        )

    if not file_bytes.lstrip().startswith(PDF_MAGIC_HEADER):
        raise InvalidFileError("File content is not a valid PDF document.")

    return clean_name


def extract_pdf_text(
    filename: str | None,
    content_type: str | None,
    file_bytes: bytes,
    max_size_bytes: int,
    temp_dir: Path,
) -> DocumentProcessResponse:
    """Persist bytes to a private temporary file, extract page text, and clean up."""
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

        pages: list[PageText] = []
        with fitz.open(temp_path) as doc:
            if doc.needs_pass:
                raise InvalidFileError(
                    "Encrypted or password-protected PDFs are not supported."
                )

            if doc.page_count == 0:
                raise InvalidFileError("PDF document contains no pages.")

            for index, page in enumerate(doc, start=1):
                raw_text = page.get_text("text") or ""
                cleaned_text = raw_text.strip()
                pages.append(
                    PageText(
                        page_number=index,
                        text=cleaned_text,
                        char_count=len(cleaned_text),
                    )
                )

        total_chars = sum(p.char_count for p in pages)
        return DocumentProcessResponse(
            document_name=safe_name,
            file_size_bytes=len(file_bytes),
            page_count=len(pages),
            total_characters=total_chars,
            pages=pages,
            processed_at=datetime.now(timezone.utc).isoformat(),
        )
    except InvalidFileError:
        raise
    except (fitz.FileDataError, RuntimeError, ValueError) as exc:
        raise PDFProcessingError(
            f"Unable to read PDF '{safe_name}'. The file may be corrupted or malformed."
        ) from exc
    finally:
        if temp_path is not None and temp_path.exists():
            try:
                os.unlink(temp_path)
            except OSError:
                pass
