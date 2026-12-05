"""Stage 6 report generation orchestration and safe download filename helpers."""

import importlib
from pathlib import Path
import re
from typing import Callable
from sqlalchemy.orm import Session

from app.reports.assembler import assemble_report_payload
from app.schemas.observation import ObservationStatus, SeverityLevel
from app.schemas.report import ReportPayload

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

_RENDERER_SPECS: dict[str, tuple[str, str, str]] = {
    "pdf": ("app.reports.pdf_renderer", "render_pdf_report", "reportlab"),
    "docx": ("app.reports.docx_renderer", "render_docx_report", "python-docx"),
    "excel": ("app.reports.excel_renderer", "render_excel_report", "openpyxl"),
}
_OPTIONAL_RENDERER_TOP_PACKAGES = {"reportlab", "docx", "openpyxl"}


class ReportGenerationError(RuntimeError):
    """Raised when rendering a report format fails unexpectedly."""


class RendererUnavailableError(ReportGenerationError):
    """Raised when an optional report renderer dependency is not installed."""


def _load_renderer(report_format: str) -> Callable[[ReportPayload], bytes]:
    """Lazily import the requested report renderer without hiding non-optional import errors."""
    spec = _RENDERER_SPECS.get(report_format)
    if spec is None:
        raise ReportGenerationError(f"Unsupported report format '{report_format}'.")

    module_path, func_name, package_label = spec
    try:
        module = importlib.import_module(module_path)
    except ModuleNotFoundError as exc:
        top_pkg = (exc.name or "").split(".")[0]
        if top_pkg in _OPTIONAL_RENDERER_TOP_PACKAGES:
            raise RendererUnavailableError(
                f"{report_format.upper()} report export is unavailable because optional "
                f"dependency '{package_label}' is not installed."
            ) from exc
        raise

    return getattr(module, func_name)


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
    if report_format not in _RENDERER_SPECS:
        raise ReportGenerationError(f"Unsupported report format '{report_format}'.")

    payload = assemble_report_payload(
        db=db,
        document_id=document_id,
        severity=severity,
        observation_status=observation_status,
        observation_category=observation_category,
    )

    renderer = _load_renderer(report_format)
    stem = sanitize_download_stem(payload.document.original_filename)
    try:
        data = renderer(payload)
    except ReportGenerationError:
        raise
    except Exception as exc:
        raise ReportGenerationError("Failed to render engineering review report.") from exc

    return data, MEDIA_TYPES[report_format], f"{stem}{FILENAME_SUFFIXES[report_format]}"
