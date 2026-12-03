"""Stage 6 report generation orchestration and safe download filename helpers."""

from pathlib import Path
import re
from sqlalchemy.orm import Session

from app.reports.assembler import assemble_report_payload
from app.reports.docx_renderer import render_docx_report
from app.reports.excel_renderer import render_excel_report
from app.reports.pdf_renderer import render_pdf_report
from app.schemas.observation import ObservationStatus, SeverityLevel

MEDIA_TYPES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "excel": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}

FILENAME_SUFFIXES = {
    "pdf": "_review_report.pdf",
    "docx": "_review_report.docx",
    "excel": "_observation_register.xlsx",
}


class ReportGenerationError(RuntimeError):
    """Raised when rendering a report format fails unexpectedly."""


def sanitize_download_stem(original_filename: str) -> str:
    """Produce a safe ASCII filename stem for Content-Disposition headers."""
    stem = Path(original_filename or "dpr_document").stem
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._-")
    return cleaned[:80] or "dpr_document"


def generate_report_bytes(
    db: Session,
    document_id: str,
    report_format: str,
    severity: SeverityLevel | None = None,
    observation_status: ObservationStatus | None = None,
    observation_category: str | None = None,
) -> tuple[bytes, str, str]:
    """Assemble persisted Stage 2–5 data and render PDF, DOCX, or Excel bytes."""
    payload = assemble_report_payload(
        db=db,
        document_id=document_id,
        severity=severity,
        observation_status=observation_status,
        observation_category=observation_category,
    )

    stem = sanitize_download_stem(payload.document.original_filename)
    try:
        if report_format == "pdf":
            data = render_pdf_report(payload)
        elif report_format == "docx":
            data = render_docx_report(payload)
        elif report_format == "excel":
            data = render_excel_report(payload)
        else:
            raise ReportGenerationError(f"Unsupported report format '{report_format}'.")
    except ReportGenerationError:
        raise
    except Exception as exc:
        raise ReportGenerationError("Failed to render engineering review report.") from exc

    return data, MEDIA_TYPES[report_format], f"{stem}{FILENAME_SUFFIXES[report_format]}"
