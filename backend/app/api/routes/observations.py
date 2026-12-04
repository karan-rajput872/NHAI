"""Stage 5 review observation, evidence, and human review API routes."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.auth import get_current_active_user
from app.core.authorization import require_document_access
from app.core.database import get_db
from app.models.user import UserRecord
from app.observations.observation_service import (
    InvalidReviewTransitionError,
    generate_observations_for_document,
    get_observation_detail,
    get_observation_evidences,
    get_observation_summary,
    list_observations,
    review_observation,
)
from app.schemas.observation import (
    ObservationDetailResponse,
    ObservationEvidenceResponse,
    ObservationGenerateResponse,
    ObservationListResponse,
    ObservationReviewRequest,
    ObservationStatus,
    ObservationSummaryResponse,
    SeverityLevel,
)
from app.services.document_service import (
    DatabaseOperationError,
    DocumentNotFoundError,
    InvalidIdentifierError,
)

router = APIRouter(prefix="/documents", tags=["observations"])


@router.post(
    "/{document_id}/observations/generate",
    response_model=ObservationGenerateResponse,
    status_code=status.HTTP_200_OK,
)
async def generate_document_observations(
    document_id: str,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ObservationGenerateResponse:
    """Generate evidence-backed review observations from persisted validation results."""
    doc = require_document_access(db, current_user, document_id, write=True)
    try:
        return await run_in_threadpool(
            generate_observations_for_document,
            db,
            doc.id,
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
    except DatabaseOperationError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc


@router.get(
    "/{document_id}/observations",
    response_model=ObservationListResponse,
)
def get_document_observations(
    document_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    severity: SeverityLevel | None = Query(None),
    observation_category: str | None = Query(None, max_length=48),
    observation_status: ObservationStatus | None = Query(None),
    rule_id: str | None = Query(None, max_length=64),
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ObservationListResponse:
    """List review observations for a document with filtering and pagination."""
    doc = require_document_access(db, current_user, document_id, write=False)
    try:
        return list_observations(
            db=db,
            document_id=doc.id,
            page=page,
            page_size=page_size,
            severity=severity,
            observation_category=observation_category,
            observation_status=observation_status,
            rule_id=rule_id,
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
    "/{document_id}/observations/summary",
    response_model=ObservationSummaryResponse,
)
def get_document_observation_summary(
    document_id: str,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ObservationSummaryResponse:
    """Return severity, review status, and category summary counts."""
    doc = require_document_access(db, current_user, document_id, write=False)
    return get_observation_summary(db=db, document_id=doc.id)


@router.get(
    "/{document_id}/observations/{observation_id}",
    response_model=ObservationDetailResponse,
)
def get_document_observation_detail(
    document_id: str,
    observation_id: str,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ObservationDetailResponse:
    """Return a single observation with full attached evidence records."""
    doc = require_document_access(db, current_user, document_id, write=False)
    try:
        return get_observation_detail(
            db=db,
            document_id=doc.id,
            observation_id=observation_id,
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
    "/{document_id}/observations/{observation_id}/evidence",
    response_model=list[ObservationEvidenceResponse],
)
def get_document_observation_evidence(
    document_id: str,
    observation_id: str,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> list[ObservationEvidenceResponse]:
    """Return all evidence records for an observation."""
    doc = require_document_access(db, current_user, document_id, write=False)
    try:
        return get_observation_evidences(
            db=db,
            document_id=doc.id,
            observation_id=observation_id,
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


@router.patch(
    "/{document_id}/observations/{observation_id}/review",
    response_model=ObservationDetailResponse,
)
def update_observation_review(
    document_id: str,
    observation_id: str,
    request: ObservationReviewRequest,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ObservationDetailResponse:
    """Transition an observation's human review status with comment/resolution note."""
    doc = require_document_access(db, current_user, document_id, observation_review=True)
    try:
        return review_observation(
            db=db,
            document_id=doc.id,
            observation_id=observation_id,
            request=request,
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
    except InvalidReviewTransitionError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except DatabaseOperationError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc
