"""Phase I engineering review workflow, state machine, assignment, and audit trail service."""

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import logging
import math
import uuid
from sqlalchemy import asc, func, select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.authorization import get_project_membership
from app.models.finding_review import FindingReviewActionRecord, FindingReviewRecord
from app.models.project import ProjectRecord
from app.models.user import UserRecord
from app.models.validation_result import ValidationResultRecord
from app.schemas.review import (
    FindingReviewDetailResponse,
    FindingReviewListResponse,
    FindingReviewResponse,
    ProjectReviewSummaryResponse,
    ReviewActionName,
    ReviewActionRequest,
    ReviewActionResponse,
    ReviewAssignmentRequest,
    ReviewCreateRequest,
    ReviewHistoryResponse,
    ReviewStatus,
)
from app.services.document_service import DatabaseOperationError, validate_uuid
from app.services.project_service import ProjectNotFoundError

logger = logging.getLogger(__name__)


class ReviewNotFoundError(LookupError):
    """Raised when a finding review or validation result does not exist."""


class ReviewConflictError(RuntimeError):
    """Raised on duplicate review creation, invalid transition, or stale version."""


class ReviewValidationError(ValueError):
    """Raised when review inputs, justification, or assignee eligibility fail validation."""


class ReviewPermissionError(PermissionError):
    """Raised when the authenticated user's role is not permitted for a review action."""


@dataclass(frozen=True)
class _TransitionSpec:
    allowed_from: frozenset[str]
    target_status: str
    decision: str | None
    requires_justification: bool
    allowed_actor_kinds: frozenset[str]  # "ADMIN", "REVIEWER_MEMBER", "ENGINEER_OWNER"


_TRANSITION_MATRIX: dict[ReviewActionName, _TransitionSpec] = {
    ReviewActionName.START_REVIEW: _TransitionSpec(
        allowed_from=frozenset(
            {
                ReviewStatus.OPEN.value,
                ReviewStatus.REQUIRES_CORRECTION.value,
                ReviewStatus.DEFERRED.value,
                ReviewStatus.REOPENED.value,
            }
        ),
        target_status=ReviewStatus.UNDER_REVIEW.value,
        decision=None,
        requires_justification=False,
        allowed_actor_kinds=frozenset({"ADMIN", "REVIEWER_MEMBER", "ENGINEER_OWNER"}),
    ),
    ReviewActionName.ACCEPT: _TransitionSpec(
        allowed_from=frozenset(
            {
                ReviewStatus.OPEN.value,
                ReviewStatus.UNDER_REVIEW.value,
                ReviewStatus.REOPENED.value,
            }
        ),
        target_status=ReviewStatus.DECISION_RECORDED.value,
        decision="ACCEPT",
        requires_justification=True,
        # Separation of duties: owning ENGINEER cannot self-accept findings.
        allowed_actor_kinds=frozenset({"ADMIN", "REVIEWER_MEMBER"}),
    ),
    ReviewActionName.REJECT: _TransitionSpec(
        allowed_from=frozenset(
            {
                ReviewStatus.OPEN.value,
                ReviewStatus.UNDER_REVIEW.value,
                ReviewStatus.REOPENED.value,
            }
        ),
        target_status=ReviewStatus.DECISION_RECORDED.value,
        decision="REJECT",
        requires_justification=True,
        allowed_actor_kinds=frozenset({"ADMIN", "REVIEWER_MEMBER"}),
    ),
    ReviewActionName.DEFER: _TransitionSpec(
        allowed_from=frozenset(
            {
                ReviewStatus.OPEN.value,
                ReviewStatus.UNDER_REVIEW.value,
                ReviewStatus.REQUIRES_CORRECTION.value,
                ReviewStatus.REOPENED.value,
            }
        ),
        target_status=ReviewStatus.DEFERRED.value,
        decision="DEFER",
        requires_justification=True,
        allowed_actor_kinds=frozenset({"ADMIN", "REVIEWER_MEMBER", "ENGINEER_OWNER"}),
    ),
    ReviewActionName.REQUEST_CORRECTION: _TransitionSpec(
        allowed_from=frozenset(
            {
                ReviewStatus.OPEN.value,
                ReviewStatus.UNDER_REVIEW.value,
                ReviewStatus.DECISION_RECORDED.value,
                ReviewStatus.REOPENED.value,
            }
        ),
        target_status=ReviewStatus.REQUIRES_CORRECTION.value,
        decision="REQUEST_CORRECTION",
        requires_justification=True,
        allowed_actor_kinds=frozenset({"ADMIN", "REVIEWER_MEMBER"}),
    ),
    ReviewActionName.MARK_RESOLVED: _TransitionSpec(
        allowed_from=frozenset(
            {
                ReviewStatus.UNDER_REVIEW.value,
                ReviewStatus.DECISION_RECORDED.value,
                ReviewStatus.REQUIRES_CORRECTION.value,
                ReviewStatus.DEFERRED.value,
                ReviewStatus.REOPENED.value,
            }
        ),
        target_status=ReviewStatus.RESOLVED.value,
        decision="MARK_RESOLVED",
        requires_justification=True,
        allowed_actor_kinds=frozenset({"ADMIN", "REVIEWER_MEMBER", "ENGINEER_OWNER"}),
    ),
    ReviewActionName.REOPEN: _TransitionSpec(
        allowed_from=frozenset(
            {
                ReviewStatus.DECISION_RECORDED.value,
                ReviewStatus.RESOLVED.value,
                ReviewStatus.DEFERRED.value,
            }
        ),
        target_status=ReviewStatus.REOPENED.value,
        decision=None,
        requires_justification=True,
        allowed_actor_kinds=frozenset({"ADMIN", "REVIEWER_MEMBER"}),
    ),
}


def compute_finding_fingerprint(project_id: str, result: ValidationResultRecord) -> str:
    """Compute a deterministic SHA-256 fingerprint stable across validation reruns."""
    attrs = result.attributes or {}
    match_key = attrs.get("match_key")
    if match_key:
        identity_part = f"match:{match_key}"
    elif result.source_entity_ids:
        identity_part = "entities:" + ",".join(sorted(str(eid) for eid in result.source_entity_ids))
    else:
        identity_part = f"summary:{result.summary.strip()}"

    payload = "|".join(
        [
            project_id,
            result.document_id,
            result.rule_id,
            result.validation_category,
            identity_part,
        ]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def build_finding_snapshot(result: ValidationResultRecord) -> dict:
    """Capture an immutable evidence snapshot from a ValidationResultRecord."""
    attrs = result.attributes or {}
    return {
        "validation_result_id": result.id,
        "document_id": result.document_id,
        "project_id": result.project_id,
        "rule_id": result.rule_id,
        "rule_name": result.rule_name,
        "rule_version": result.rule_version,
        "validation_category": result.validation_category,
        "validation_status": result.validation_status,
        "summary": result.summary,
        "explanation": result.explanation,
        "expected_value": result.expected_value,
        "observed_value": result.observed_value,
        "difference": result.difference,
        "tolerance": result.tolerance,
        "source_entity_ids": list(result.source_entity_ids or []),
        "source_references": list(result.source_references or []),
        "validation_scope": attrs.get("validation_scope"),
        "compared_document_ids": attrs.get("compared_document_ids"),
        "contributing_document_ids": attrs.get("contributing_document_ids"),
        "evaluation_trace": attrs.get("evaluation_trace"),
        "evaluated_at": result.evaluated_at.isoformat() if result.evaluated_at else None,
    }


def _resolve_actor_kind(db: Session, user: UserRecord, project: ProjectRecord) -> str:
    if user.role == "ADMIN":
        return "ADMIN"
    if user.role == "ENGINEER" and project.owner_user_id == user.id:
        return "ENGINEER_OWNER"
    if user.role == "REVIEWER" and get_project_membership(db, project.id, user.id) is not None:
        return "REVIEWER_MEMBER"
    if user.role == "ENGINEER" and get_project_membership(db, project.id, user.id) is not None:
        return "ENGINEER_OWNER"
    return "UNAUTHORIZED"


def _validate_assignee(db: Session, project: ProjectRecord, user_id: str | None) -> str | None:
    if user_id is None:
        return None
    clean_uid = validate_uuid(user_id)
    assignee = db.get(UserRecord, clean_uid)
    if assignee is None or not assignee.is_active:
        raise ReviewValidationError("Assigned user does not exist or is inactive.")
    if assignee.role == "ADMIN" or project.owner_user_id == assignee.id:
        return assignee.id
    if get_project_membership(db, project.id, assignee.id) is not None:
        return assignee.id
    raise ReviewValidationError(
        "Assignee must be an active member or owner of this project."
    )


def create_finding_review(
    db: Session,
    *,
    project: ProjectRecord,
    current_user: UserRecord,
    payload: ReviewCreateRequest,
) -> FindingReviewDetailResponse:
    """Create a durable finding review and initial audit action inside a single transaction."""
    clean_val_id = validate_uuid(payload.validation_result_id)
    val_rec = db.get(ValidationResultRecord, clean_val_id)
    if val_rec is None:
        raise ReviewNotFoundError(f"Validation result '{clean_val_id}' not found.")

    if val_rec.project_id is not None and val_rec.project_id != project.id:
        raise ReviewValidationError(
            "Validation result belongs to a different project."
        )

    assignee_id = _validate_assignee(db, project, payload.assigned_to_user_id)
    fingerprint = compute_finding_fingerprint(project.id, val_rec)
    snapshot = build_finding_snapshot(val_rec)
    now = datetime.now(timezone.utc)
    review_id = str(uuid.uuid4())

    review = FindingReviewRecord(
        id=review_id,
        project_id=project.id,
        primary_document_id=val_rec.document_id,
        validation_result_id=val_rec.id,
        finding_fingerprint=fingerprint,
        rule_id=val_rec.rule_id,
        rule_version=val_rec.rule_version,
        validation_category=val_rec.validation_category,
        status=ReviewStatus.OPEN.value,
        latest_decision=None,
        assigned_to_user_id=assignee_id,
        created_by_user_id=current_user.id,
        version=1,
        finding_snapshot=snapshot,
        created_at=now,
        updated_at=now,
    )
    action = FindingReviewActionRecord(
        id=str(uuid.uuid4()),
        review_id=review_id,
        actor_user_id=current_user.id,
        action_type="CREATED",
        previous_status=None,
        new_status=ReviewStatus.OPEN.value,
        decision=None,
        justification=(payload.justification or "").strip() or None,
        previous_assignee_id=None,
        new_assignee_id=assignee_id,
        evidence_references=snapshot.get("source_references"),
        created_at=now,
    )

    try:
        db.add(review)
        db.flush()
        db.add(action)
        db.commit()
        db.refresh(review)
    except IntegrityError as exc:
        db.rollback()
        raise ReviewConflictError(
            "A review already exists for this finding in the project."
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Failed to create finding review for project_id=%s", project.id)
        raise DatabaseOperationError("Failed to create finding review.") from exc

    return FindingReviewDetailResponse.model_validate(review)


def get_review_or_raise(db: Session, review_id: str) -> FindingReviewRecord:
    clean_id = validate_uuid(review_id)
    review = db.get(FindingReviewRecord, clean_id)
    if review is None:
        raise ReviewNotFoundError(f"Finding review '{clean_id}' not found.")
    return review


def list_project_reviews(
    db: Session,
    *,
    project: ProjectRecord,
    page: int = 1,
    page_size: int = 25,
    status_filter: ReviewStatus | None = None,
    decision_filter: str | None = None,
    validation_category: str | None = None,
    assigned_to_user_id: str | None = None,
    rule_id: str | None = None,
) -> FindingReviewListResponse:
    """List paginated finding reviews for an authorized project."""
    filters = [FindingReviewRecord.project_id == project.id]
    if status_filter is not None:
        filters.append(FindingReviewRecord.status == status_filter.value)
    if decision_filter and decision_filter.strip():
        filters.append(FindingReviewRecord.latest_decision == decision_filter.strip().upper())
    if validation_category and validation_category.strip():
        filters.append(FindingReviewRecord.validation_category == validation_category.strip().lower())
    if assigned_to_user_id and assigned_to_user_id.strip():
        filters.append(FindingReviewRecord.assigned_to_user_id == validate_uuid(assigned_to_user_id))
    if rule_id and rule_id.strip():
        filters.append(FindingReviewRecord.rule_id == rule_id.strip())

    total_records = int(
        db.scalar(select(func.count(FindingReviewRecord.id)).where(*filters)) or 0
    )
    rows = list(
        db.scalars(
            select(FindingReviewRecord)
            .where(*filters)
            .order_by(asc(FindingReviewRecord.created_at), asc(FindingReviewRecord.id))
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    total_pages = max(1, math.ceil(total_records / page_size)) if total_records > 0 else 0
    return FindingReviewListResponse(
        project_id=project.id,
        project_name=project.name,
        items=[FindingReviewResponse.model_validate(r) for r in rows],
        total_records=total_records,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def execute_review_action(
    db: Session,
    *,
    review: FindingReviewRecord,
    project: ProjectRecord,
    current_user: UserRecord,
    payload: ReviewActionRequest,
) -> FindingReviewDetailResponse:
    """Execute a deterministic state-machine transition with optimistic concurrency and audit logging."""
    spec = _TRANSITION_MATRIX[payload.action]
    actor_kind = _resolve_actor_kind(db, current_user, project)
    if actor_kind not in spec.allowed_actor_kinds:
        raise ReviewPermissionError(
            f"Role '{current_user.role}' is not authorized to perform '{payload.action.value}'."
        )

    if review.status not in spec.allowed_from:
        raise ReviewConflictError(
            f"Cannot perform '{payload.action.value}' from status '{review.status}'."
        )

    justification = (payload.justification or "").strip()
    if spec.requires_justification and not justification:
        raise ReviewValidationError(
            f"Action '{payload.action.value}' requires a non-empty justification."
        )

    now = datetime.now(timezone.utc)
    new_resolved_at = now if spec.target_status == ReviewStatus.RESOLVED.value else (
        None if spec.target_status == ReviewStatus.REOPENED.value else review.resolved_at
    )
    new_decision = spec.decision if spec.decision is not None else (
        None if spec.target_status == ReviewStatus.REOPENED.value else review.latest_decision
    )
    new_due_date = payload.target_due_date if payload.target_due_date is not None else review.target_due_date
    prev_status = review.status

    try:
        upd = db.execute(
            update(FindingReviewRecord)
            .where(
                FindingReviewRecord.id == review.id,
                FindingReviewRecord.version == payload.expected_version,
            )
            .values(
                status=spec.target_status,
                latest_decision=new_decision,
                target_due_date=new_due_date,
                resolved_at=new_resolved_at,
                updated_at=now,
                version=payload.expected_version + 1,
            )
        )
        if upd.rowcount == 0:
            db.rollback()
            raise ReviewConflictError(
                "Review was modified concurrently (version mismatch). Reload and retry."
            )

        action_type = (
            "REOPENED"
            if payload.action == ReviewActionName.REOPEN
            else ("START_REVIEW" if payload.action == ReviewActionName.START_REVIEW else "DECISION")
        )
        db.add(
            FindingReviewActionRecord(
                id=str(uuid.uuid4()),
                review_id=review.id,
                actor_user_id=current_user.id,
                action_type=action_type,
                previous_status=prev_status,
                new_status=spec.target_status,
                decision=spec.decision,
                justification=justification or None,
                previous_assignee_id=review.assigned_to_user_id,
                new_assignee_id=review.assigned_to_user_id,
                evidence_references=payload.evidence_references,
                created_at=now,
            )
        )
        db.commit()
    except (ReviewConflictError, ReviewPermissionError, ReviewValidationError):
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database error executing review action for review_id=%s", review.id)
        raise DatabaseOperationError("Failed to record review action.") from exc

    db.expire_all()
    updated = get_review_or_raise(db, review.id)
    return FindingReviewDetailResponse.model_validate(updated)


def assign_review(
    db: Session,
    *,
    review: FindingReviewRecord,
    project: ProjectRecord,
    current_user: UserRecord,
    payload: ReviewAssignmentRequest,
) -> FindingReviewDetailResponse:
    """Assign, reassign, or unassign a review with optimistic concurrency and audit logging."""
    if not (current_user.role == "ADMIN" or (current_user.role == "ENGINEER" and project.owner_user_id == current_user.id)):
        raise ReviewPermissionError(
            "Only ADMIN or the project-owning ENGINEER may assign or reassign reviews."
        )

    new_assignee_id = _validate_assignee(db, project, payload.assigned_to_user_id)
    prev_assignee_id = review.assigned_to_user_id
    now = datetime.now(timezone.utc)

    if new_assignee_id is None:
        action_type = "UNASSIGNED"
    elif prev_assignee_id is None:
        action_type = "ASSIGNED"
    else:
        action_type = "REASSIGNED"

    try:
        upd = db.execute(
            update(FindingReviewRecord)
            .where(
                FindingReviewRecord.id == review.id,
                FindingReviewRecord.version == payload.expected_version,
            )
            .values(
                assigned_to_user_id=new_assignee_id,
                updated_at=now,
                version=payload.expected_version + 1,
            )
        )
        if upd.rowcount == 0:
            db.rollback()
            raise ReviewConflictError(
                "Review was modified concurrently (version mismatch). Reload and retry."
            )

        db.add(
            FindingReviewActionRecord(
                id=str(uuid.uuid4()),
                review_id=review.id,
                actor_user_id=current_user.id,
                action_type=action_type,
                previous_status=review.status,
                new_status=review.status,
                decision=None,
                justification=(payload.justification or "").strip() or None,
                previous_assignee_id=prev_assignee_id,
                new_assignee_id=new_assignee_id,
                created_at=now,
            )
        )
        db.commit()
    except ReviewConflictError:
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database error assigning review_id=%s", review.id)
        raise DatabaseOperationError("Failed to update review assignment.") from exc

    db.expire_all()
    updated = get_review_or_raise(db, review.id)
    return FindingReviewDetailResponse.model_validate(updated)


def get_review_history(db: Session, *, review: FindingReviewRecord) -> ReviewHistoryResponse:
    """Return chronological append-only action history for a review."""
    actions = list(
        db.scalars(
            select(FindingReviewActionRecord)
            .where(FindingReviewActionRecord.review_id == review.id)
            .order_by(
                asc(FindingReviewActionRecord.created_at),
                asc(FindingReviewActionRecord.id),
            )
        ).all()
    )
    return ReviewHistoryResponse(
        review_id=review.id,
        project_id=review.project_id,
        total_actions=len(actions),
        actions=[ReviewActionResponse.model_validate(a) for a in actions],
    )


def get_project_review_summary(
    db: Session,
    *,
    project: ProjectRecord,
) -> ProjectReviewSummaryResponse:
    """Compute SQL-aggregated project review dashboard metrics without N+1 queries."""
    total_reviews = int(
        db.scalar(
            select(func.count(FindingReviewRecord.id)).where(
                FindingReviewRecord.project_id == project.id
            )
        )
        or 0
    )
    unassigned_reviews = int(
        db.scalar(
            select(func.count(FindingReviewRecord.id)).where(
                FindingReviewRecord.project_id == project.id,
                FindingReviewRecord.assigned_to_user_id.is_(None),
            )
        )
        or 0
    )
    status_rows = db.execute(
        select(FindingReviewRecord.status, func.count(FindingReviewRecord.id))
        .where(FindingReviewRecord.project_id == project.id)
        .group_by(FindingReviewRecord.status)
    ).all()
    counts_by_status = {str(s): int(c) for s, c in status_rows}

    decision_rows = db.execute(
        select(FindingReviewRecord.latest_decision, func.count(FindingReviewRecord.id))
        .where(
            FindingReviewRecord.project_id == project.id,
            FindingReviewRecord.latest_decision.is_not(None),
        )
        .group_by(FindingReviewRecord.latest_decision)
    ).all()
    counts_by_decision = {str(d): int(c) for d, c in decision_rows}

    cat_rows = db.execute(
        select(FindingReviewRecord.validation_category, func.count(FindingReviewRecord.id))
        .where(FindingReviewRecord.project_id == project.id)
        .group_by(FindingReviewRecord.validation_category)
    ).all()
    counts_by_category = {str(cat): int(c) for cat, c in cat_rows}

    assignee_rows = db.execute(
        select(FindingReviewRecord.assigned_to_user_id, func.count(FindingReviewRecord.id))
        .where(
            FindingReviewRecord.project_id == project.id,
            FindingReviewRecord.assigned_to_user_id.is_not(None),
        )
        .group_by(FindingReviewRecord.assigned_to_user_id)
    ).all()
    counts_by_assignee = {str(uid): int(c) for uid, c in assignee_rows}

    pending_workload = sum(
        cnt
        for st, cnt in counts_by_status.items()
        if st != ReviewStatus.RESOLVED.value
    )

    return ProjectReviewSummaryResponse(
        project_id=project.id,
        project_name=project.name,
        total_reviews=total_reviews,
        unassigned_reviews=unassigned_reviews,
        pending_workload=pending_workload,
        counts_by_status=counts_by_status,
        counts_by_decision=counts_by_decision,
        counts_by_category=counts_by_category,
        counts_by_assignee=counts_by_assignee,
    )


def relink_reviews_after_revalidation(
    db: Session,
    *,
    project_id: str | None,
    new_records: list[ValidationResultRecord],
) -> None:
    """Safely re-link FindingReviewRecord.validation_result_id only on unique, compatible matches."""
    if not project_id or not new_records:
        return

    fp_to_candidates: dict[str, list[ValidationResultRecord]] = {}
    for rec in new_records:
        fp = compute_finding_fingerprint(project_id, rec)
        fp_to_candidates.setdefault(fp, []).append(rec)

    existing_reviews = list(
        db.scalars(
            select(FindingReviewRecord).where(
                FindingReviewRecord.project_id == project_id,
                FindingReviewRecord.finding_fingerprint.in_(list(fp_to_candidates.keys())),
            )
        ).all()
    )
    for rev in existing_reviews:
        candidates = fp_to_candidates.get(rev.finding_fingerprint, [])
        # Require a unique candidate; never arbitrarily pick among ambiguous matches.
        if len(candidates) != 1:
            logger.warning(
                "Skipping auto-relink for review_id=%s: %d candidates matched fingerprint=%s",
                rev.id,
                len(candidates),
                rev.finding_fingerprint,
            )
            continue

        candidate = candidates[0]
        snap = rev.finding_snapshot or {}
        if (
            candidate.rule_version != rev.rule_version
            or candidate.observed_value != snap.get("observed_value")
            or candidate.expected_value != snap.get("expected_value")
            or candidate.validation_status != snap.get("validation_status")
            or (
                rev.primary_document_id is not None
                and candidate.document_id != rev.primary_document_id
            )
        ):
            logger.info(
                "Skipping auto-relink for review_id=%s: material finding attributes changed.",
                rev.id,
            )
            continue

        rev.validation_result_id = candidate.id
