"""Stage 6 downloadable engineering review report endpoints (PDF, DOCX, Excel)."""

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.auth import get_current_active_user
from app.core.authorization import require_document_access
from app.core.database import get_db
from app.models.user import UserRecord
from app.reports.report_service import (
    RendererUnavailableError,
    ReportGenerationError,
    generate_report_bytes,
)
from app.schemas.observation import ObservationStatus, SeverityLevel
from app.services.document_service import DocumentNotFoundError, InvalidIdentifierError

router = APIRouter(prefix="/documents", tags=["reports"])


async def _serve_report(
    document_id: str,
    report_format: str,
    severity: SeverityLevel | None,
    observation_status: ObservationStatus | None,
    observation_category: str | None,
    db: Session,
) -> Response:
    try:
        content, media_type, filename = await run_in_threadpool(
            generate_report_bytes,
            db,
            document_id,
            report_format,
            severity,
            observation_status,
            observation_category,
        )
        return Response(
            content=content,
            media_type=media_type,
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
            },
        )
    except InvalidIdentifierError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except DocumentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except RendererUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except ReportGenerationError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc


@router.get("/{document_id}/reports/pdf")
async def download_pdf_report(
    document_id: str,
    severity: SeverityLevel | None = Query(None),
    observation_status: ObservationStatus | None = Query(None),
    observation_category: str | None = Query(None, max_length=48),
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> Response:
    """Download a formatted PDF engineering review report."""
    doc = require_document_access(db, current_user, document_id, write=False)
    return await _serve_report(
        document_id=doc.id,
        report_format="pdf",
        severity=severity,
        observation_status=observation_status,
        observation_category=observation_category,
        db=db,
    )


@router.get("/{document_id}/reports/docx")
async def download_docx_report(
    document_id: str,
    severity: SeverityLevel | None = Query(None),
    observation_status: ObservationStatus | None = Query(None),
    observation_category: str | None = Query(None, max_length=48),
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> Response:
    """Download an editable Word (.docx) engineering review report."""
    doc = require_document_access(db, current_user, document_id, write=False)
    return await _serve_report(
        document_id=doc.id,
        report_format="docx",
        severity=severity,
        observation_status=observation_status,
        observation_category=observation_category,
        db=db,
    )


@router.get("/{document_id}/reports/excel")
async def download_excel_report(
    document_id: str,
    severity: SeverityLevel | None = Query(None),
    observation_status: ObservationStatus | None = Query(None),
    observation_category: str | None = Query(None, max_length=48),
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> Response:
    """Download a 4-sheet Excel (.xlsx) observation and evidence register."""
    doc = require_document_access(db, current_user, document_id, write=False)
    return await _serve_report(
        document_id=doc.id,
        report_format="excel",
        severity=severity,
        observation_status=observation_status,
        observation_category=observation_category,
        db=db,
    )
