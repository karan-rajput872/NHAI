"""Phase J project risk register, lifecycle, override, assessment history, and trend emission."""

from dataclasses import dataclass
from datetime import datetime, timezone
import logging
import math
import uuid
from sqlalchemy import asc, desc, func, select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.authorization import get_project_membership
from app.models.finding_review import FindingReviewRecord
from app.models.project import ProjectRecord
from app.models.risk_intelligence import (
    ProjectRiskRecord,
    RiskActionRecord,
    RiskAssessmentRecord,
    RiskTrendEventRecord,
)
from app.models.user import UserRecord
from app.models.validation_result import ValidationResultRecord
from app.schemas.risk import (
    LinkedReviewSummary,
    ProjectRiskDetailResponse,
    ProjectRiskListResponse,
    ProjectRiskResponse,
    RiskActionName,
    RiskActionRequest,
    RiskActionResponse,
    RiskAssessmentResponse,
    RiskAssessmentSummaryResponse,
    RiskAssessRunResponse,
    RiskAssignmentRequest,
    RiskCreateRequest,
    RiskOverrideRequest,
    RiskPriority,
    RiskStatus,
    RiskUpdateRequest,
)
from app.services.document_service import DatabaseOperationError, validate_uuid
from app.services.review_service import compute_finding_fingerprint
from app.services.risk_scoring_service import (
    DEFAULT_SCORING_POLICY,
    PROVISIONAL_DISCLAIMER,
    RiskScoringPolicy,
    score_finding_for_risk,
)

logger = logging.getLogger(__name__)


class RiskNotFoundError(LookupError):
    """Raised when a risk or source finding is not found."""


class RiskConflictError(RuntimeError):
    """Raised on duplicate risk, invalid lifecycle transition, or stale version."""


class RiskValidationError(ValueError):
    """Raised when risk inputs, justification, or assignee eligibility fail."""


class RiskPermissionError(PermissionError):
    """Raised when the user's role is not permitted for a risk operation."""


@dataclass(frozen=True)
class _RiskTransitionSpec:
    allowed_from: frozenset[str]
    target_status: str
    requires_justification: bool
    allowed_actor_kinds: frozenset[str]


_RISK_TRANSITIONS: dict[RiskActionName, _RiskTransitionSpec] = {
    RiskActionName.START_REVIEW: _RiskTransitionSpec(
        allowed_from=frozenset({RiskStatus.OPEN.value, RiskStatus.REOPENED.value}),
        target_status=RiskStatus.UNDER_REVIEW.value,
        requires_justification=False,
        allowed_actor_kinds=frozenset({"ADMIN", "ENGINEER_OWNER", "REVIEWER_MEMBER"}),
    ),
    RiskActionName.PLAN_MITIGATION: _RiskTransitionSpec(
        allowed_from=frozenset(
            {RiskStatus.OPEN.value, RiskStatus.UNDER_REVIEW.value, RiskStatus.REOPENED.value}
        ),
        target_status=RiskStatus.MITIGATION_PLANNED.value,
        requires_justification=True,
        allowed_actor_kinds=frozenset({"ADMIN", "ENGINEER_OWNER"}),
    ),
    RiskActionName.START_MITIGATION: _RiskTransitionSpec(
        allowed_from=frozenset(
            {RiskStatus.MITIGATION_PLANNED.value, RiskStatus.UNDER_REVIEW.value}
        ),
        target_status=RiskStatus.MITIGATION_IN_PROGRESS.value,
        requires_justification=False,
        allowed_actor_kinds=frozenset({"ADMIN", "ENGINEER_OWNER"}),
    ),
    RiskActionName.START_MONITORING: _RiskTransitionSpec(
        allowed_from=frozenset(
            {
                RiskStatus.UNDER_REVIEW.value,
                RiskStatus.MITIGATION_PLANNED.value,
                RiskStatus.MITIGATION_IN_PROGRESS.value,
            }
        ),
        target_status=RiskStatus.MONITORING.value,
        requires_justification=True,
        allowed_actor_kinds=frozenset({"ADMIN", "ENGINEER_OWNER", "REVIEWER_MEMBER"}),
    ),
    RiskActionName.RESOLVE: _RiskTransitionSpec(
        allowed_from=frozenset(
            {
                RiskStatus.UNDER_REVIEW.value,
                RiskStatus.MITIGATION_PLANNED.value,
                RiskStatus.MITIGATION_IN_PROGRESS.value,
                RiskStatus.MONITORING.value,
                RiskStatus.REOPENED.value,
            }
        ),
        target_status=RiskStatus.RESOLVED.value,
        requires_justification=True,
        allowed_actor_kinds=frozenset({"ADMIN", "ENGINEER_OWNER", "REVIEWER_MEMBER"}),
    ),
    RiskActionName.CLOSE: _RiskTransitionSpec(
        allowed_from=frozenset({RiskStatus.RESOLVED.value}),
        target_status=RiskStatus.CLOSED.value,
        requires_justification=True,
        allowed_actor_kinds=frozenset({"ADMIN", "REVIEWER_MEMBER"}),
    ),
    RiskActionName.REOPEN: _RiskTransitionSpec(
        allowed_from=frozenset({RiskStatus.RESOLVED.value, RiskStatus.CLOSED.value}),
        target_status=RiskStatus.REOPENED.value,
        requires_justification=True,
        allowed_actor_kinds=frozenset({"ADMIN", "REVIEWER_MEMBER"}),
    ),
}


def _resolve_actor_kind(db: Session, user: UserRecord, project: ProjectRecord) -> str:
    if user.role == "ADMIN":
        return "ADMIN"
    if user.role == "ENGINEER":
        if project.owner_user_id == user.id or get_project_membership(db, project.id, user.id) is not None:
            return "ENGINEER_OWNER"
    if user.role == "REVIEWER" and get_project_membership(db, project.id, user.id) is not None:
        return "REVIEWER_MEMBER"
    return "UNAUTHORIZED"


def _validate_assignee(db: Session, project: ProjectRecord, user_id: str | None) -> str | None:
    if user_id is None:
        return None
    clean_uid = validate_uuid(user_id)
    assignee = db.get(UserRecord, clean_uid)
    if assignee is None or not assignee.is_active:
        raise RiskValidationError("Assigned user does not exist or is inactive.")
    if assignee.role == "ADMIN" or project.owner_user_id == assignee.id:
        return assignee.id
    if get_project_membership(db, project.id, assignee.id) is not None:
        return assignee.id
    raise RiskValidationError("Assignee must be an active member or owner of this project.")


def get_risk_or_raise(db: Session, risk_id: str) -> ProjectRiskRecord:
    clean_id = validate_uuid(risk_id)
    risk = db.get(ProjectRiskRecord, clean_id)
    if risk is None:
        raise RiskNotFoundError(f"Project risk '{clean_id}' not found.")
    return risk


def _build_linked_review(db: Session, risk: ProjectRiskRecord) -> LinkedReviewSummary | None:
    if not risk.finding_review_id:
        return None
    rev = db.get(FindingReviewRecord, risk.finding_review_id)
    if rev is None:
        return None
    return LinkedReviewSummary(
        review_id=rev.id,
        status=rev.status,
        latest_decision=rev.latest_decision,
        assigned_to_user_id=rev.assigned_to_user_id,
        awaiting_action=rev.status in {"OPEN", "UNDER_REVIEW", "REQUIRES_CORRECTION", "REOPENED"},
    )


def to_risk_detail_response(db: Session, risk: ProjectRiskRecord) -> ProjectRiskDetailResponse:
    base = ProjectRiskResponse.model_validate(risk)
    return ProjectRiskDetailResponse(
        **base.model_dump(),
        source_references=list(risk.source_references or []),
        linked_review=_build_linked_review(db, risk),
    )


def assess_project_risks(
    db: Session,
    *,
    project: ProjectRecord,
    current_user: UserRecord,
    policy: RiskScoringPolicy = DEFAULT_SCORING_POLICY,
) -> RiskAssessRunResponse:
    """Assess actionable project findings into the risk register with immutable snapshots and trend events."""
    now = datetime.now(timezone.utc)
    findings = list(
        db.scalars(
            select(ValidationResultRecord)
            .where(ValidationResultRecord.project_id == project.id)
            .order_by(asc(ValidationResultRecord.rule_id), asc(ValidationResultRecord.id))
        ).all()
    )
    actionable = [
        f for f in findings if f.validation_status in {"FAIL", "REVIEW_REQUIRED", "ERROR"}
    ]

    reviews_by_fp = {
        r.finding_fingerprint: r
        for r in db.scalars(
            select(FindingReviewRecord).where(FindingReviewRecord.project_id == project.id)
        ).all()
    }
    existing_by_fp = {
        r.risk_fingerprint: r
        for r in db.scalars(
            select(ProjectRiskRecord).where(ProjectRiskRecord.project_id == project.id)
        ).all()
    }

    risks_created = 0
    risks_reassessed = 0
    trend_events = 0
    seen_fps: set[str] = set()

    try:
        for val in actionable:
            fp = compute_finding_fingerprint(project.id, val)
            if fp in seen_fps:
                continue
            seen_fps.add(fp)

            linked_rev = reviews_by_fp.get(fp)
            existing_risk = existing_by_fp.get(fp)
            prev_assessments = 0
            if existing_risk is not None:
                prev_assessments = int(
                    db.scalar(
                        select(func.count(RiskAssessmentRecord.id)).where(
                            RiskAssessmentRecord.risk_id == existing_risk.id
                        )
                    )
                    or 0
                )

            scored = score_finding_for_risk(
                val,
                review_status=linked_rev.status if linked_rev else None,
                recurrence_count=prev_assessments + 1,
                policy=policy,
            )

            if existing_risk is None:
                risk_id = str(uuid.uuid4())
                risk_obj = ProjectRiskRecord(
                    id=risk_id,
                    project_id=project.id,
                    finding_review_id=linked_rev.id if linked_rev else None,
                    validation_result_id=val.id,
                    primary_document_id=val.document_id,
                    risk_fingerprint=fp,
                    title=val.summary[:240],
                    description=val.explanation,
                    risk_category=val.validation_category,
                    status=RiskStatus.OPEN.value,
                    system_score=scored["risk_score"],
                    system_priority=scored["risk_level"],
                    human_priority_override=None,
                    effective_priority=scored["risk_level"],
                    risk_model_version=policy.model_version,
                    evidence_confidence=scored["confidence_score"],
                    created_by_user_id=current_user.id,
                    version=1,
                    source_finding_ids=[val.id],
                    source_document_ids=scored["contributing_docs"],
                    source_references=list(val.source_references or []),
                    first_detected_at=now,
                    last_detected_at=now,
                    last_assessed_at=now,
                )
                db.add(risk_obj)
                db.flush()
                db.add(
                    RiskActionRecord(
                        id=str(uuid.uuid4()),
                        risk_id=risk_id,
                        actor_user_id=current_user.id,
                        action_type="CREATED",
                        previous_status=None,
                        new_status=RiskStatus.OPEN.value,
                        previous_priority=None,
                        new_priority=scored["risk_level"],
                        justification="Assessed from deterministic validation finding.",
                        created_at=now,
                    )
                )
                db.add(
                    RiskTrendEventRecord(
                        id=str(uuid.uuid4()),
                        project_id=project.id,
                        risk_id=risk_id,
                        event_type="NEW_RISK",
                        risk_model_version=policy.model_version,
                        previous_level=None,
                        new_level=scored["risk_level"],
                        previous_score=None,
                        new_score=scored["risk_score"],
                        details={"rule_id": val.rule_id},
                        recorded_at=now,
                    )
                )
                risks_created += 1
                trend_events += 1
                target_risk = risk_obj
            else:
                prev_level = existing_risk.system_priority
                prev_score = existing_risk.system_score
                existing_risk.finding_review_id = linked_rev.id if linked_rev else existing_risk.finding_review_id
                existing_risk.validation_result_id = val.id
                existing_risk.last_detected_at = now
                existing_risk.last_assessed_at = now
                existing_risk.system_score = scored["risk_score"]
                existing_risk.system_priority = scored["risk_level"]
                existing_risk.risk_model_version = policy.model_version
                existing_risk.evidence_confidence = scored["confidence_score"]
                if existing_risk.human_priority_override is None:
                    existing_risk.effective_priority = scored["risk_level"]
                if val.id not in (existing_risk.source_finding_ids or []):
                    existing_risk.source_finding_ids = list(existing_risk.source_finding_ids or []) + [val.id]
                existing_risk.source_document_ids = scored["contributing_docs"]
                existing_risk.source_references = list(val.source_references or [])

                event_type = "PERSISTING_RISK"
                if prev_score is not None and scored["risk_score"] is not None:
                    if scored["risk_score"] > prev_score:
                        event_type = "PRIORITY_INCREASED"
                    elif scored["risk_score"] < prev_score:
                        event_type = "PRIORITY_DECREASED"

                db.add(
                    RiskTrendEventRecord(
                        id=str(uuid.uuid4()),
                        project_id=project.id,
                        risk_id=existing_risk.id,
                        event_type=event_type,
                        risk_model_version=policy.model_version,
                        previous_level=prev_level,
                        new_level=scored["risk_level"],
                        previous_score=prev_score,
                        new_score=scored["risk_score"],
                        details={"rule_id": val.rule_id},
                        recorded_at=now,
                    )
                )
                risks_reassessed += 1
                trend_events += 1
                target_risk = existing_risk

            db.add(
                RiskAssessmentRecord(
                    id=str(uuid.uuid4()),
                    risk_id=target_risk.id,
                    project_id=project.id,
                    risk_model_version=policy.model_version,
                    risk_score=scored["risk_score"],
                    risk_level=scored["risk_level"],
                    severity_score=scored["severity_score"],
                    impact_score=scored["impact_score"],
                    recurrence_count=scored["recurrence_count"],
                    confidence_score=scored["confidence_score"],
                    scope_count=scored["scope_count"],
                    review_state_at_assessment=linked_rev.status if linked_rev else None,
                    human_override_at_assessment=target_risk.human_priority_override,
                    calculation_explanation=scored["calculation_explanation"],
                    source_finding_ids=[val.id],
                    source_document_ids=scored["contributing_docs"],
                    assessed_at=now,
                )
            )

        # Track risks whose findings disappeared from the latest actionable set
        for fp, old_risk in existing_by_fp.items():
            if fp not in seen_fps and old_risk.status not in {RiskStatus.RESOLVED.value, RiskStatus.CLOSED.value}:
                db.add(
                    RiskTrendEventRecord(
                        id=str(uuid.uuid4()),
                        project_id=project.id,
                        risk_id=old_risk.id,
                        event_type="FINDING_DISAPPEARED",
                        risk_model_version=policy.model_version,
                        previous_level=old_risk.effective_priority,
                        new_level=old_risk.effective_priority,
                        previous_score=old_risk.system_score,
                        new_score=old_risk.system_score,
                        details={"reason": "Finding absent from current actionable validation set"},
                        recorded_at=now,
                    )
                )
                trend_events += 1

        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database error assessing project risks for project_id=%s", project.id)
        raise DatabaseOperationError("Failed to assess project risks.") from exc

    return RiskAssessRunResponse(
        project_id=project.id,
        risk_model_version=policy.model_version,
        total_findings_inspected=len(findings),
        risks_created=risks_created,
        risks_reassessed=risks_reassessed,
        trend_events_recorded=trend_events,
        assessed_at=now,
    )


def create_single_risk(
    db: Session,
    *,
    project: ProjectRecord,
    current_user: UserRecord,
    payload: RiskCreateRequest,
    policy: RiskScoringPolicy = DEFAULT_SCORING_POLICY,
) -> ProjectRiskDetailResponse:
    """Create a single project risk explicitly from a ValidationResultRecord."""
    clean_val_id = validate_uuid(payload.validation_result_id)
    val = db.get(ValidationResultRecord, clean_val_id)
    if val is None:
        raise RiskNotFoundError(f"Validation result '{clean_val_id}' not found.")
    if val.project_id is not None and val.project_id != project.id:
        raise RiskValidationError("Validation result belongs to a different project.")

    assignee_id = _validate_assignee(db, project, payload.assigned_to_user_id)
    fp = compute_finding_fingerprint(project.id, val)
    linked_rev = db.scalars(
        select(FindingReviewRecord).where(
            FindingReviewRecord.project_id == project.id,
            FindingReviewRecord.finding_fingerprint == fp,
        )
    ).first()
    scored = score_finding_for_risk(
        val,
        review_status=linked_rev.status if linked_rev else None,
        recurrence_count=1,
        policy=policy,
    )
    now = datetime.now(timezone.utc)
    risk_id = str(uuid.uuid4())
    risk = ProjectRiskRecord(
        id=risk_id,
        project_id=project.id,
        finding_review_id=linked_rev.id if linked_rev else None,
        validation_result_id=val.id,
        primary_document_id=val.document_id,
        risk_fingerprint=fp,
        title=val.summary[:240],
        description=val.explanation,
        risk_category=val.validation_category,
        status=RiskStatus.OPEN.value,
        system_score=scored["risk_score"],
        system_priority=scored["risk_level"],
        human_priority_override=None,
        effective_priority=scored["risk_level"],
        risk_model_version=policy.model_version,
        evidence_confidence=scored["confidence_score"],
        assigned_to_user_id=assignee_id,
        created_by_user_id=current_user.id,
        mitigation_notes=(payload.mitigation_notes or "").strip() or None,
        version=1,
        source_finding_ids=[val.id],
        source_document_ids=scored["contributing_docs"],
        source_references=list(val.source_references or []),
        first_detected_at=now,
        last_detected_at=now,
        last_assessed_at=now,
    )
    try:
        db.add(risk)
        db.flush()
        db.add(
            RiskAssessmentRecord(
                id=str(uuid.uuid4()),
                risk_id=risk_id,
                project_id=project.id,
                risk_model_version=policy.model_version,
                risk_score=scored["risk_score"],
                risk_level=scored["risk_level"],
                severity_score=scored["severity_score"],
                impact_score=scored["impact_score"],
                recurrence_count=1,
                confidence_score=scored["confidence_score"],
                scope_count=scored["scope_count"],
                review_state_at_assessment=linked_rev.status if linked_rev else None,
                calculation_explanation=scored["calculation_explanation"],
                source_finding_ids=[val.id],
                source_document_ids=scored["contributing_docs"],
                assessed_at=now,
            )
        )
        db.add(
            RiskActionRecord(
                id=str(uuid.uuid4()),
                risk_id=risk_id,
                actor_user_id=current_user.id,
                action_type="CREATED",
                previous_status=None,
                new_status=RiskStatus.OPEN.value,
                new_priority=scored["risk_level"],
                new_assignee_id=assignee_id,
                justification="Risk created manually from validation finding.",
                created_at=now,
            )
        )
        db.commit()
        db.refresh(risk)
    except IntegrityError as exc:
        db.rollback()
        raise RiskConflictError("A risk already exists for this finding in the project.") from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise DatabaseOperationError("Failed to create project risk.") from exc

    return to_risk_detail_response(db, risk)


def list_project_risks(
    db: Session,
    *,
    project: ProjectRecord,
    page: int = 1,
    page_size: int = 25,
    priority: RiskPriority | None = None,
    status_filter: RiskStatus | None = None,
    risk_category: str | None = None,
    assigned_to_user_id: str | None = None,
    search: str | None = None,
    sort_by: str = "score_desc",
) -> ProjectRiskListResponse:
    """List paginated, filtered, and sorted project risks."""
    filters = [ProjectRiskRecord.project_id == project.id]
    if priority is not None:
        filters.append(ProjectRiskRecord.effective_priority == priority.value)
    if status_filter is not None:
        filters.append(ProjectRiskRecord.status == status_filter.value)
    if risk_category and risk_category.strip():
        filters.append(ProjectRiskRecord.risk_category == risk_category.strip().lower())
    if assigned_to_user_id and assigned_to_user_id.strip():
        filters.append(ProjectRiskRecord.assigned_to_user_id == validate_uuid(assigned_to_user_id))
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(
            ProjectRiskRecord.title.ilike(pattern) | ProjectRiskRecord.description.ilike(pattern)
        )

    total_records = int(db.scalar(select(func.count(ProjectRiskRecord.id)).where(*filters)) or 0)
    if sort_by == "newest":
        order = (desc(ProjectRiskRecord.first_detected_at), asc(ProjectRiskRecord.id))
    else:
        order = (desc(ProjectRiskRecord.system_score), asc(ProjectRiskRecord.id))

    rows = list(
        db.scalars(
            select(ProjectRiskRecord)
            .where(*filters)
            .order_by(*order)
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    total_pages = max(1, math.ceil(total_records / page_size)) if total_records > 0 else 0
    return ProjectRiskListResponse(
        project_id=project.id,
        project_name=project.name,
        items=[ProjectRiskResponse.model_validate(r) for r in rows],
        total_records=total_records,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def update_risk_metadata(
    db: Session,
    *,
    risk: ProjectRiskRecord,
    project: ProjectRecord,
    current_user: UserRecord,
    payload: RiskUpdateRequest,
) -> ProjectRiskDetailResponse:
    """Update operational notes or due date with optimistic concurrency."""
    if _resolve_actor_kind(db, current_user, project) not in {"ADMIN", "ENGINEER_OWNER"}:
        raise RiskPermissionError("Only ADMIN or project-owning ENGINEER may update risk metadata.")

    upd = db.execute(
        update(ProjectRiskRecord)
        .where(
            ProjectRiskRecord.id == risk.id,
            ProjectRiskRecord.version == payload.expected_version,
        )
        .values(
            mitigation_notes=(
                payload.mitigation_notes.strip() if payload.mitigation_notes is not None else risk.mitigation_notes
            ),
            target_due_date=(
                payload.target_due_date if payload.target_due_date is not None else risk.target_due_date
            ),
            version=payload.expected_version + 1,
        )
    )
    if upd.rowcount == 0:
        db.rollback()
        raise RiskConflictError("Risk was modified concurrently (version mismatch).")
    db.commit()
    db.expire_all()
    return to_risk_detail_response(db, get_risk_or_raise(db, risk.id))


def execute_risk_action(
    db: Session,
    *,
    risk: ProjectRiskRecord,
    project: ProjectRecord,
    current_user: UserRecord,
    payload: RiskActionRequest,
) -> ProjectRiskDetailResponse:
    """Execute a controlled risk lifecycle transition with optimistic concurrency and audit trail."""
    spec = _RISK_TRANSITIONS[payload.action]
    actor_kind = _resolve_actor_kind(db, current_user, project)
    if actor_kind not in spec.allowed_actor_kinds:
        raise RiskPermissionError(
            f"Role '{current_user.role}' is not authorized to perform '{payload.action.value}'."
        )
    if risk.status not in spec.allowed_from:
        raise RiskConflictError(
            f"Cannot perform '{payload.action.value}' from risk status '{risk.status}'."
        )
    justification = (payload.justification or "").strip()
    if spec.requires_justification and not justification:
        raise RiskValidationError(f"Action '{payload.action.value}' requires a justification.")

    now = datetime.now(timezone.utc)
    prev_status = risk.status
    new_resolved_at = now if spec.target_status == RiskStatus.RESOLVED.value else (
        None if spec.target_status == RiskStatus.REOPENED.value else risk.resolved_at
    )
    new_closed_at = now if spec.target_status == RiskStatus.CLOSED.value else (
        None if spec.target_status == RiskStatus.REOPENED.value else risk.closed_at
    )

    try:
        upd = db.execute(
            update(ProjectRiskRecord)
            .where(
                ProjectRiskRecord.id == risk.id,
                ProjectRiskRecord.version == payload.expected_version,
            )
            .values(
                status=spec.target_status,
                mitigation_notes=(
                    payload.mitigation_notes.strip()
                    if payload.mitigation_notes is not None
                    else risk.mitigation_notes
                ),
                target_due_date=(
                    payload.target_due_date if payload.target_due_date is not None else risk.target_due_date
                ),
                resolved_at=new_resolved_at,
                closed_at=new_closed_at,
                version=payload.expected_version + 1,
            )
        )
        if upd.rowcount == 0:
            db.rollback()
            raise RiskConflictError("Risk was modified concurrently (version mismatch).")

        db.add(
            RiskActionRecord(
                id=str(uuid.uuid4()),
                risk_id=risk.id,
                actor_user_id=current_user.id,
                action_type=payload.action.value,
                previous_status=prev_status,
                new_status=spec.target_status,
                justification=justification or None,
                created_at=now,
            )
        )
        if spec.target_status in {RiskStatus.RESOLVED.value, RiskStatus.REOPENED.value}:
            db.add(
                RiskTrendEventRecord(
                    id=str(uuid.uuid4()),
                    project_id=project.id,
                    risk_id=risk.id,
                    event_type=(
                        "RISK_RESOLVED"
                        if spec.target_status == RiskStatus.RESOLVED.value
                        else "RISK_REOPENED"
                    ),
                    risk_model_version=risk.risk_model_version,
                    previous_level=risk.effective_priority,
                    new_level=risk.effective_priority,
                    previous_score=risk.system_score,
                    new_score=risk.system_score,
                    details={"actor_user_id": current_user.id},
                    recorded_at=now,
                )
            )
        db.commit()
    except (RiskConflictError, RiskPermissionError, RiskValidationError):
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        raise DatabaseOperationError("Failed to execute risk action.") from exc

    db.expire_all()
    return to_risk_detail_response(db, get_risk_or_raise(db, risk.id))


def override_risk_priority(
    db: Session,
    *,
    risk: ProjectRiskRecord,
    project: ProjectRecord,
    current_user: UserRecord,
    payload: RiskOverrideRequest,
) -> ProjectRiskDetailResponse:
    """Record a human operational priority override while preserving system_score and validation output."""
    if _resolve_actor_kind(db, current_user, project) not in {"ADMIN", "REVIEWER_MEMBER"}:
        raise RiskPermissionError("Only ADMIN or project REVIEWER may override operational risk priority.")

    now = datetime.now(timezone.utc)
    prev_prio = risk.effective_priority
    try:
        upd = db.execute(
            update(ProjectRiskRecord)
            .where(
                ProjectRiskRecord.id == risk.id,
                ProjectRiskRecord.version == payload.expected_version,
            )
            .values(
                human_priority_override=payload.new_priority.value,
                effective_priority=payload.new_priority.value,
                version=payload.expected_version + 1,
            )
        )
        if upd.rowcount == 0:
            db.rollback()
            raise RiskConflictError("Risk was modified concurrently (version mismatch).")

        db.add(
            RiskActionRecord(
                id=str(uuid.uuid4()),
                risk_id=risk.id,
                actor_user_id=current_user.id,
                action_type="PRIORITY_OVERRIDE",
                previous_status=risk.status,
                new_status=risk.status,
                previous_priority=prev_prio,
                new_priority=payload.new_priority.value,
                justification=payload.justification.strip(),
                created_at=now,
            )
        )
        db.commit()
    except RiskConflictError:
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        raise DatabaseOperationError("Failed to record priority override.") from exc

    db.expire_all()
    return to_risk_detail_response(db, get_risk_or_raise(db, risk.id))


def assign_risk(
    db: Session,
    *,
    risk: ProjectRiskRecord,
    project: ProjectRecord,
    current_user: UserRecord,
    payload: RiskAssignmentRequest,
) -> ProjectRiskDetailResponse:
    """Assign, reassign, or unassign a risk with optimistic concurrency."""
    if _resolve_actor_kind(db, current_user, project) not in {"ADMIN", "ENGINEER_OWNER"}:
        raise RiskPermissionError("Only ADMIN or project-owning ENGINEER may assign risks.")

    new_assignee = _validate_assignee(db, project, payload.assigned_to_user_id)
    prev_assignee = risk.assigned_to_user_id
    action_type = "UNASSIGNED" if new_assignee is None else ("ASSIGNED" if prev_assignee is None else "REASSIGNED")
    now = datetime.now(timezone.utc)

    try:
        upd = db.execute(
            update(ProjectRiskRecord)
            .where(
                ProjectRiskRecord.id == risk.id,
                ProjectRiskRecord.version == payload.expected_version,
            )
            .values(
                assigned_to_user_id=new_assignee,
                version=payload.expected_version + 1,
            )
        )
        if upd.rowcount == 0:
            db.rollback()
            raise RiskConflictError("Risk was modified concurrently (version mismatch).")

        db.add(
            RiskActionRecord(
                id=str(uuid.uuid4()),
                risk_id=risk.id,
                actor_user_id=current_user.id,
                action_type=action_type,
                previous_status=risk.status,
                new_status=risk.status,
                previous_assignee_id=prev_assignee,
                new_assignee_id=new_assignee,
                justification=(payload.justification or "").strip() or None,
                created_at=now,
            )
        )
        db.commit()
    except RiskConflictError:
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        raise DatabaseOperationError("Failed to assign risk.") from exc

    db.expire_all()
    return to_risk_detail_response(db, get_risk_or_raise(db, risk.id))


def get_risk_history(db: Session, *, risk: ProjectRiskRecord) -> list[RiskActionResponse]:
    rows = list(
        db.scalars(
            select(RiskActionRecord)
            .where(RiskActionRecord.risk_id == risk.id)
            .order_by(asc(RiskActionRecord.created_at), asc(RiskActionRecord.id))
        ).all()
    )
    return [RiskActionResponse.model_validate(r) for r in rows]


def get_risk_assessments(db: Session, *, risk: ProjectRiskRecord) -> list[RiskAssessmentResponse]:
    rows = list(
        db.scalars(
            select(RiskAssessmentRecord)
            .where(RiskAssessmentRecord.risk_id == risk.id)
            .order_by(desc(RiskAssessmentRecord.assessed_at))
        ).all()
    )
    return [RiskAssessmentResponse.model_validate(r) for r in rows]


def get_project_assessment_summary(
    db: Session,
    *,
    project: ProjectRecord,
) -> RiskAssessmentSummaryResponse:
    total = int(
        db.scalar(
            select(func.count(ProjectRiskRecord.id)).where(
                ProjectRiskRecord.project_id == project.id
            )
        )
        or 0
    )
    prio_rows = db.execute(
        select(ProjectRiskRecord.effective_priority, func.count(ProjectRiskRecord.id))
        .where(ProjectRiskRecord.project_id == project.id)
        .group_by(ProjectRiskRecord.effective_priority)
    ).all()
    status_rows = db.execute(
        select(ProjectRiskRecord.status, func.count(ProjectRiskRecord.id))
        .where(ProjectRiskRecord.project_id == project.id)
        .group_by(ProjectRiskRecord.status)
    ).all()
    cat_rows = db.execute(
        select(ProjectRiskRecord.risk_category, func.count(ProjectRiskRecord.id))
        .where(ProjectRiskRecord.project_id == project.id)
        .group_by(ProjectRiskRecord.risk_category)
    ).all()
    unresolved_high = int(
        db.scalar(
            select(func.count(ProjectRiskRecord.id)).where(
                ProjectRiskRecord.project_id == project.id,
                ProjectRiskRecord.effective_priority.in_(
                    [RiskPriority.CRITICAL.value, RiskPriority.HIGH.value]
                ),
                ProjectRiskRecord.status.notin_(
                    [RiskStatus.RESOLVED.value, RiskStatus.CLOSED.value]
                ),
            )
        )
        or 0
    )
    return RiskAssessmentSummaryResponse(
        project_id=project.id,
        project_name=project.name,
        risk_model_version=DEFAULT_SCORING_POLICY.model_version,
        disclaimer=PROVISIONAL_DISCLAIMER,
        total_risks=total,
        counts_by_priority={str(k): int(v) for k, v in prio_rows},
        counts_by_status={str(k): int(v) for k, v in status_rows},
        counts_by_category={str(k): int(v) for k, v in cat_rows},
        unresolved_high_or_critical=unresolved_high,
    )
