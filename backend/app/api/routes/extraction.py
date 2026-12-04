"""Stage 3 structured highway entity extraction API routes."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.auth import get_current_active_user
from app.core.authorization import require_document_access
from app.core.database import get_db
from app.models.user import UserRecord
from app.schemas.extraction import (
    EntityExtractionStatus,
    EntityType,
    ExtractedEntityResponse,
    ExtractionListResponse,
    ExtractionRunResponse,
    ExtractionSummaryResponse,
)
from app.services.document_service import (
    DatabaseOperationError,
    DocumentNotFoundError,
    InvalidIdentifierError,
)
from app.services.extraction_service import (
    get_extracted_entity,
    get_extraction_summary,
    list_extracted_entities,
    run_document_extraction,
)

router = APIRouter(prefix="/documents", tags=["extraction"])


@router.post(
    "/{document_id}/extract",
    response_model=ExtractionRunResponse,
    status_code=status.HTTP_200_OK,
)
async def extract_document_entities(
    document_id: str,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ExtractionRunResponse:
    """Run idempotent Stage 3 structured extraction on an authorized document."""
    doc = require_document_access(db, current_user, document_id, write=True)
    try:
        return await run_in_threadpool(run_document_extraction, db, doc.id)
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
    except DatabaseOperationError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc


@router.get(
    "/{document_id}/extraction",
    response_model=ExtractionListResponse,
)
def get_document_extraction(
    document_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    entity_type: EntityType | None = Query(None),
    extraction_status: EntityExtractionStatus | None = Query(None),
    page_number: int | None = Query(None, ge=1),
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ExtractionListResponse:
    """List extracted highway engineering entities with filtering and pagination."""
    doc = require_document_access(db, current_user, document_id, write=False)
    try:
        return list_extracted_entities(
            db=db,
            document_id=doc.id,
            page=page,
            page_size=page_size,
            entity_type=entity_type,
            extraction_status=extraction_status,
            page_number=page_number,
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


@router.get(
    "/{document_id}/extraction/summary",
    response_model=ExtractionSummaryResponse,
)
def get_document_extraction_summary(
    document_id: str,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ExtractionSummaryResponse:
    """Return summary counts of extracted entities for a document."""
    doc = require_document_access(db, current_user, document_id, write=False)
    return get_extraction_summary(db=db, document_id=doc.id)


@router.get(
    "/{document_id}/extraction/{entity_id}",
    response_model=ExtractedEntityResponse,
)
def get_document_extracted_entity(
    document_id: str,
    entity_id: str,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ExtractedEntityResponse:
    """Return a single extracted entity with full provenance."""
    doc = require_document_access(db, current_user, document_id, write=False)
    try:
        return get_extracted_entity(
            db=db,
            document_id=doc.id,
            entity_id=entity_id,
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
