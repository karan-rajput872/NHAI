"""Phase J routes for risk intelligence, correlation, analytics, trends, executive reporting, and AI explanations."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.core.auth import get_current_active_user
from app.core.authorization import require_project_access
from app.core.database import get_db
from app.models.user import UserRecord
from app.schemas.risk import (
    ExecutiveSummaryResponse,
    ProjectRiskDetailResponse,
    ProjectRiskListResponse,
    ReviewAnalyticsResponse,
    ReviewBottlenecksResponse,
    RiskActionRequest,
    RiskActionResponse,
    RiskAssessRunResponse,
    RiskAssessmentResponse,
    RiskAssessmentSummaryResponse,
    RiskAssignmentRequest,
    RiskCorrelationGroupResponse,
    RiskCreateRequest,
    RiskExplanationCreateRequest,
    RiskExplanationResponse,
    RiskExplanationReviewRequest,
    RiskOverrideRequest,
    RiskPriority,
    RiskStatus,
    RiskTrendsResponse,
    RiskUpdateRequest,
)
from app.services.document_service import DatabaseOperationError, InvalidIdentifierError
from app.services.executive_report_service import (
    build_executive_summary,
    export_risk_register_bytes,
)
from app.services.risk_analytics_service import (
    detect_review_bottlenecks,
    get_review_analytics,
)
from app.services.risk_correlation_service import (
    correlate_project_risks,
    get_correlation_group,
    list_project_correlations,
)
from app.services.risk_explanation_service import (
    generate_risk_explanation,
    get_explanation_or_raise,
    list_risk_explanations,
    review_risk_explanation,
)
from app.services.risk_register_service import (
    RiskConflictError,
    RiskNotFoundError,
    RiskPermissionError,
    RiskValidationError,
    assess_project_risks,
    assign_risk,
    create_single_risk,
    execute_risk_action,
    get_project_assessment_summary,
    get_risk_assessments,
    get_risk_history,
    get_risk_or_raise,
    list_project_risks,
    override_risk_priority,
    to_risk_detail_response,
    update_risk_metadata,
)
from app.services.risk_trend_service import get_project_risk_trends

router = APIRouter(tags=["risks"])


def _raise_http(exc: Exception) -> None:
    if isinstance(exc, (InvalidIdentifierError, RiskValidationError)):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if isinstance(exc, RiskNotFoundError):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    if isinstance(exc, RiskConflictError):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    if isinstance(exc, RiskPermissionError):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    if isinstance(exc, DatabaseOperationError):
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc
    raise exc


@router.post(
    "/projects/{project_id}/risks/assess",
    response_model=RiskAssessRunResponse,
    status_code=status.HTTP_200_OK,
)
def assess_project_risks_endpoint(
    project_id: str,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> RiskAssessRunResponse:
    """Assess or reassess all project validation findings into the project risk register."""
    proj = require_project_access(db, current_user, project_id, write=True)
    try:
        return assess_project_risks(db, project=proj, current_user=current_user)
    except Exception as exc:
        _raise_http(exc)


@router.post(
    "/projects/{project_id}/risks",
    response_model=ProjectRiskDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_project_risk_endpoint(
    project_id: str,
    payload: RiskCreateRequest,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ProjectRiskDetailResponse:
    """Create a project risk explicitly from an existing validation finding."""
    proj = require_project_access(db, current_user, project_id, write=True)
    try:
        return create_single_risk(db, project=proj, current_user=current_user, payload=payload)
    except Exception as exc:
        _raise_http(exc)


@router.get(
    "/projects/{project_id}/risks",
    response_model=ProjectRiskListResponse,
    status_code=status.HTTP_200_OK,
)
def list_project_risks_endpoint(
    project_id: str,
    priority: RiskPriority | None = Query(default=None),
    risk_status: RiskStatus | None = Query(default=None, alias="status"),
    risk_category: str | None = Query(default=None),
    assigned_to: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ProjectRiskListResponse:
    """List project risks with optional filtering and pagination."""
    proj = require_project_access(db, current_user, project_id, write=False)
    try:
        return list_project_risks(
            db,
            project=proj,
            priority=priority,
            status_filter=risk_status,
            risk_category=risk_category,
            assigned_to_user_id=assigned_to,
            page=page,
            page_size=page_size,
        )
    except Exception as exc:
        _raise_http(exc)


@router.get(
    "/projects/{project_id}/risks/summary",
    response_model=RiskAssessmentSummaryResponse,
    status_code=status.HTTP_200_OK,
)
def get_project_risk_summary_endpoint(
    project_id: str,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> RiskAssessmentSummaryResponse:
    """Return aggregated risk register summary for a project."""
    proj = require_project_access(db, current_user, project_id, write=False)
    return get_project_assessment_summary(db, project=proj)


@router.get(
    "/risks/{risk_id}",
    response_model=ProjectRiskDetailResponse,
    status_code=status.HTTP_200_OK,
)
def get_risk_detail_endpoint(
    risk_id: str,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ProjectRiskDetailResponse:
    """Get detailed information for a project risk."""
    try:
        risk = get_risk_or_raise(db, risk_id)
    except Exception as exc:
        _raise_http(exc)
    require_project_access(db, current_user, risk.project_id, write=False)
    return to_risk_detail_response(db, risk)


@router.patch(
    "/risks/{risk_id}",
    response_model=ProjectRiskDetailResponse,
    status_code=status.HTTP_200_OK,
)
def update_risk_endpoint(
    risk_id: str,
    payload: RiskUpdateRequest,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ProjectRiskDetailResponse:
    """Update operational risk notes or target due date."""
    try:
        risk = get_risk_or_raise(db, risk_id)
    except Exception as exc:
        _raise_http(exc)
    proj = require_project_access(db, current_user, risk.project_id, write=True)
    try:
        return update_risk_metadata(db, risk=risk, project=proj, current_user=current_user, payload=payload)
    except Exception as exc:
        _raise_http(exc)


@router.post(
    "/risks/{risk_id}/actions",
    response_model=ProjectRiskDetailResponse,
    status_code=status.HTTP_200_OK,
)
def execute_risk_action_endpoint(
    risk_id: str,
    payload: RiskActionRequest,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ProjectRiskDetailResponse:
    """Transition a risk through its controlled operational lifecycle."""
    try:
        risk = get_risk_or_raise(db, risk_id)
    except Exception as exc:
        _raise_http(exc)
    proj = require_project_access(db, current_user, risk.project_id, write=True)
    try:
        return execute_risk_action(db, risk=risk, project=proj, current_user=current_user, payload=payload)
    except Exception as exc:
        _raise_http(exc)


@router.post(
    "/risks/{risk_id}/override-priority",
    response_model=ProjectRiskDetailResponse,
    status_code=status.HTTP_200_OK,
)
def override_risk_priority_endpoint(
    risk_id: str,
    payload: RiskOverrideRequest,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ProjectRiskDetailResponse:
    """Apply a human operational priority override without mutating system score."""
    try:
        risk = get_risk_or_raise(db, risk_id)
    except Exception as exc:
        _raise_http(exc)
    proj = require_project_access(db, current_user, risk.project_id, write=True)
    try:
        return override_risk_priority(db, risk=risk, project=proj, current_user=current_user, payload=payload)
    except Exception as exc:
        _raise_http(exc)


@router.post(
    "/risks/{risk_id}/assign",
    response_model=ProjectRiskDetailResponse,
    status_code=status.HTTP_200_OK,
)
def assign_risk_endpoint(
    risk_id: str,
    payload: RiskAssignmentRequest,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ProjectRiskDetailResponse:
    """Assign, reassign, or unassign a project risk."""
    try:
        risk = get_risk_or_raise(db, risk_id)
    except Exception as exc:
        _raise_http(exc)
    proj = require_project_access(db, current_user, risk.project_id, write=True)
    try:
        return assign_risk(db, risk=risk, project=proj, current_user=current_user, payload=payload)
    except Exception as exc:
        _raise_http(exc)


@router.get(
    "/risks/{risk_id}/history",
    response_model=list[RiskActionResponse],
    status_code=status.HTTP_200_OK,
)
def get_risk_history_endpoint(
    risk_id: str,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> list[RiskActionResponse]:
    """Return append-only operational audit history for a risk."""
    try:
        risk = get_risk_or_raise(db, risk_id)
    except Exception as exc:
        _raise_http(exc)
    require_project_access(db, current_user, risk.project_id, write=False)
    return get_risk_history(db, risk=risk)


@router.get(
    "/risks/{risk_id}/assessments",
    response_model=list[RiskAssessmentResponse],
    status_code=status.HTTP_200_OK,
)
def get_risk_assessments_endpoint(
    risk_id: str,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> list[RiskAssessmentResponse]:
    """Return immutable historical assessment snapshots for a risk."""
    try:
        risk = get_risk_or_raise(db, risk_id)
    except Exception as exc:
        _raise_http(exc)
    require_project_access(db, current_user, risk.project_id, write=False)
    return get_risk_assessments(db, risk=risk)


@router.post(
    "/projects/{project_id}/risks/correlate",
    response_model=list[RiskCorrelationGroupResponse],
    status_code=status.HTTP_200_OK,
)
def correlate_project_risks_endpoint(
    project_id: str,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> list[RiskCorrelationGroupResponse]:
    """Run conservative cross-document risk correlation for a project."""
    proj = require_project_access(db, current_user, project_id, write=True)
    try:
        groups = correlate_project_risks(db, project=proj)
        return [RiskCorrelationGroupResponse.model_validate(g) for g in groups]
    except Exception as exc:
        _raise_http(exc)


@router.get(
    "/projects/{project_id}/risk-correlations",
    response_model=list[RiskCorrelationGroupResponse],
    status_code=status.HTTP_200_OK,
)
def list_project_correlations_endpoint(
    project_id: str,
    match_classification: str | None = Query(default=None),
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> list[RiskCorrelationGroupResponse]:
    """List persisted risk correlation groups for a project."""
    proj = require_project_access(db, current_user, project_id, write=False)
    try:
        groups = list_project_correlations(
            db, project_id=proj.id, match_classification=match_classification
        )
        return [RiskCorrelationGroupResponse.model_validate(g) for g in groups]
    except Exception as exc:
        _raise_http(exc)


@router.get(
    "/projects/{project_id}/risk-correlations/{correlation_id}",
    response_model=RiskCorrelationGroupResponse,
    status_code=status.HTTP_200_OK,
)
def get_correlation_group_endpoint(
    project_id: str,
    correlation_id: str,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> RiskCorrelationGroupResponse:
    """Retrieve a specific project correlation group."""
    proj = require_project_access(db, current_user, project_id, write=False)
    try:
        group = get_correlation_group(db, project_id=proj.id, group_id=correlation_id)
        return RiskCorrelationGroupResponse.model_validate(group)
    except Exception as exc:
        _raise_http(exc)


@router.get(
    "/projects/{project_id}/analytics/reviews",
    response_model=ReviewAnalyticsResponse,
    status_code=status.HTTP_200_OK,
)
def get_review_analytics_endpoint(
    project_id: str,
    window_days: int | None = Query(default=None, ge=1, le=3650),
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ReviewAnalyticsResponse:
    """Compute SQL-aggregated Phase I review workflow analytics for a project."""
    proj = require_project_access(db, current_user, project_id, write=False)
    return get_review_analytics(
        db,
        project=proj,
        window_days=window_days,
        start_date=start_date,
        end_date=end_date,
    )


@router.get(
    "/projects/{project_id}/analytics/bottlenecks",
    response_model=ReviewBottlenecksResponse,
    status_code=status.HTTP_200_OK,
)
def get_review_bottlenecks_endpoint(
    project_id: str,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ReviewBottlenecksResponse:
    """Detect transparent operational review bottlenecks for a project."""
    proj = require_project_access(db, current_user, project_id, write=False)
    return detect_review_bottlenecks(db, project=proj)


@router.get(
    "/projects/{project_id}/risk-trends",
    response_model=RiskTrendsResponse,
    status_code=status.HTTP_200_OK,
)
def get_project_risk_trends_endpoint(
    project_id: str,
    event_type: str | None = Query(default=None),
    model_version: str | None = Query(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> RiskTrendsResponse:
    """Return historical risk trend events and baseline metadata for a project."""
    proj = require_project_access(db, current_user, project_id, write=False)
    return get_project_risk_trends(
        db,
        project=proj,
        event_type=event_type,
        model_version=model_version,
        limit=limit,
    )


@router.get(
    "/projects/{project_id}/executive-summary",
    response_model=ExecutiveSummaryResponse,
    status_code=status.HTTP_200_OK,
)
def get_executive_summary_endpoint(
    project_id: str,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> ExecutiveSummaryResponse:
    """Return evidence-backed executive intelligence overview for a project."""
    proj = require_project_access(db, current_user, project_id, write=False)
    return build_executive_summary(db, project=proj)


@router.get(
    "/projects/{project_id}/reports/risk-register",
    status_code=status.HTTP_200_OK,
)
def export_risk_register_endpoint(
    project_id: str,
    export_format: str = Query(default="json", alias="format"),
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> Response:
    """Export project risk register and executive summary as JSON, XLSX, or PDF."""
    proj = require_project_access(db, current_user, project_id, write=False)
    try:
        content, media_type, filename = export_risk_register_bytes(
            db, project=proj, export_format=export_format
        )
        return Response(
            content=content,
            media_type=media_type,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    except Exception as exc:
        _raise_http(exc)


@router.post(
    "/risks/{risk_id}/explanations",
    response_model=RiskExplanationResponse,
    status_code=status.HTTP_201_CREATED,
)
def generate_risk_explanation_endpoint(
    risk_id: str,
    payload: RiskExplanationCreateRequest,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> RiskExplanationResponse:
    """Generate an evidence-grounded risk explanation (AI if configured, else deterministic fallback)."""
    try:
        risk = get_risk_or_raise(db, risk_id)
    except Exception as exc:
        _raise_http(exc)
    proj = require_project_access(db, current_user, risk.project_id, write=True)
    try:
        record = generate_risk_explanation(
            db,
            risk=risk,
            project=proj,
            current_user=current_user,
            use_ai_if_available=payload.use_ai_if_available,
        )
        return RiskExplanationResponse.model_validate(record)
    except Exception as exc:
        _raise_http(exc)


@router.get(
    "/risks/{risk_id}/explanations",
    response_model=list[RiskExplanationResponse],
    status_code=status.HTTP_200_OK,
)
def list_risk_explanations_endpoint(
    risk_id: str,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> list[RiskExplanationResponse]:
    """List explanations generated for a risk."""
    try:
        risk = get_risk_or_raise(db, risk_id)
    except Exception as exc:
        _raise_http(exc)
    require_project_access(db, current_user, risk.project_id, write=False)
    records = list_risk_explanations(db, risk_id=risk.id, project_id=risk.project_id)
    return [RiskExplanationResponse.model_validate(r) for r in records]


@router.post(
    "/explanations/{explanation_id}/review",
    response_model=RiskExplanationResponse,
    status_code=status.HTTP_200_OK,
)
def review_risk_explanation_endpoint(
    explanation_id: str,
    payload: RiskExplanationReviewRequest,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> RiskExplanationResponse:
    """Approve or reject a generated risk explanation."""
    try:
        explanation = get_explanation_or_raise(db, explanation_id)
    except Exception as exc:
        _raise_http(exc)
    require_project_access(db, current_user, explanation.project_id, write=True)
    try:
        updated = review_risk_explanation(
            db,
            explanation=explanation,
            current_user=current_user,
            approved=payload.approved,
            approval_note=payload.approval_note,
        )
        return RiskExplanationResponse.model_validate(updated)
    except Exception as exc:
        _raise_http(exc)
