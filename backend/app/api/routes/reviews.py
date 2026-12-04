"""Phase I engineering finding review, assignment, decision, and audit-history routes."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.auth import get_current_active_user
from app.core.authorization import require_project_access
from app.core.database import get_db
from app.models.user import UserRecord
from app.schemas.review import (
    FindingReviewDetailResponse,
    FindingReviewListResponse,
    ProjectReviewSummaryResponse,
    ReviewActionRequest,
    ReviewAssignmentRequest,
    ReviewCreateRequest,
    ReviewHistoryResponse,
    ReviewStatus,
)
from app.services.document_service import DatabaseOperationError, InvalidIdentifierError
from app.services.review_service import (
    ReviewConflictError,
    ReviewNotFoundError,
    ReviewPermissionError,
    ReviewValidationError,
    assign_review,
    create_finding_review,
    execute_review_action,
    get_project_review_summary,
    get_review_history,
    get_review_or_raise,
    list_project_reviews,
)

router = APIRouter(tags=["reviews"])


@router.post(
    "/projects/{project_id}/reviews",
    response_model=FindingReviewDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_review_endpoint(
    project_id: str,
    payload: ReviewCreateRequest,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> FindingReviewDetailResponse:
    """Open a durable engineering review for an existing validation finding."""
    proj = require_project_access(db, current_user, project_id, write=False)
    try:
        return create_finding_review(
            db,
            project=proj,
            current_user=current_user,
            payload=payload,
        )
    except InvalidIdentifierError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except ReviewValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except ReviewNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ReviewConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except DatabaseOperationError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)
        ) from exc


@router.get(
    "/projects/{project_id}/reviews",
    response_model=FindingReviewListResponse,
)
def list_project_reviews_endpoint(
    project_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    status_filter: ReviewStatus | None = Query(None, alias="status"),
    decision: str | None = Query(None, max_length=32),
    validation_category: str | None = Query(None, max_length=48),
    assigned_to_user_id: str | None = Query(None, max_length=64),
    rule_id: str | None = Query(None, max_length=64),
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> FindingReviewListResponse:
    """List paginated finding reviews for an authorized project."""
    proj = require_project_access(db, current_user, project_id, write=False)
    try:
        return list_project_reviews(
            db,
            project=proj,
            page=page,
            page_size=page_size,
            status_filter=status_filter,
            decision_filter=decision,
            validation_category=validation_category,
            assigned_to_user_id=assigned_to_user_id,
            rule_id=rule_id,
        )
    except InvalidIdentifierError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get(
    "/projects/{project_id}/reviews/summary",
    response_model=ProjectReviewSummaryResponse,
)
def get_project_review_summary_endpoint(
    project_id: str,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ProjectReviewSummaryResponse:
    """Return SQL-aggregated project review dashboard metrics."""
    proj = require_project_access(db, current_user, project_id, write=False)
    return get_project_review_summary(db, project=proj)


@router.get(
    "/reviews/{review_id}",
    response_model=FindingReviewDetailResponse,
)
def get_review_detail_endpoint(
    review_id: str,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> FindingReviewDetailResponse:
    """Retrieve a single finding review with full evidence snapshot."""
    try:
        review = get_review_or_raise(db, review_id)
    except InvalidIdentifierError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except ReviewNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    require_project_access(db, current_user, review.project_id, write=False)
    return FindingReviewDetailResponse.model_validate(review)


@router.post(
    "/reviews/{review_id}/actions",
    response_model=FindingReviewDetailResponse,
)
def execute_review_action_endpoint(
    review_id: str,
    payload: ReviewActionRequest,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> FindingReviewDetailResponse:
    """Execute a deterministic state transition or engineering decision on a review."""
    try:
        review = get_review_or_raise(db, review_id)
    except InvalidIdentifierError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except ReviewNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    proj = require_project_access(db, current_user, review.project_id, write=False)
    try:
        return execute_review_action(
            db,
            review=review,
            project=proj,
            current_user=current_user,
            payload=payload,
        )
    except ReviewPermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ReviewValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    except ReviewConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except DatabaseOperationError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)
        ) from exc


@router.patch(
    "/reviews/{review_id}/assignment",
    response_model=FindingReviewDetailResponse,
)
def assign_review_endpoint(
    review_id: str,
    payload: ReviewAssignmentRequest,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> FindingReviewDetailResponse:
    """Assign, reassign, or unassign a finding review."""
    try:
        review = get_review_or_raise(db, review_id)
    except InvalidIdentifierError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except ReviewNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    proj = require_project_access(db, current_user, review.project_id, write=False)
    try:
        return assign_review(
            db,
            review=review,
            project=proj,
            current_user=current_user,
            payload=payload,
        )
    except ReviewPermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except (InvalidIdentifierError, ReviewValidationError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except ReviewConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except DatabaseOperationError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)
        ) from exc


@router.get(
    "/reviews/{review_id}/history",
    response_model=ReviewHistoryResponse,
)
def get_review_history_endpoint(
    review_id: str,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ReviewHistoryResponse:
    """Return chronological append-only action history for a finding review."""
    try:
        review = get_review_or_raise(db, review_id)
    except InvalidIdentifierError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except ReviewNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    require_project_access(db, current_user, review.project_id, write=False)
    return get_review_history(db, review=review)
