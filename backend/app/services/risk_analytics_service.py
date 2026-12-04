"""SQL-aggregated Phase I review workflow analytics & operational bottleneck detection (Phase J)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from statistics import median

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.finding_review import FindingReviewActionRecord, FindingReviewRecord
from app.models.project import ProjectRecord
from app.models.risk_intelligence import ProjectRiskRecord
from app.schemas.risk import (
    ReviewAnalyticsResponse,
    ReviewBottleneckItem,
    ReviewBottlenecksResponse,
)

OPEN_REVIEW_STATUSES = {"OPEN", "ASSIGNED", "IN_REVIEW", "CORRECTION_REQUESTED", "REOPENED"}


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def get_review_analytics(
    db: Session,
    *,
    project: ProjectRecord,
    window_days: int | None = None,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
) -> ReviewAnalyticsResponse:
    """Compute SQL-aggregated Phase I review workflow metrics and calendar-hour turnarounds."""
    now = datetime.now(timezone.utc)
    effective_start = _ensure_utc(start_date)
    effective_end = _ensure_utc(end_date)
    if window_days is not None and effective_start is None:
        effective_start = now - timedelta(days=window_days)

    def _apply_window(query):
        q = query.filter(FindingReviewRecord.project_id == project.id)
        if effective_start is not None:
            q = q.filter(FindingReviewRecord.created_at >= effective_start)
        if effective_end is not None:
            q = q.filter(FindingReviewRecord.created_at <= effective_end)
        return q

    total_reviews = int(
        _apply_window(db.query(func.count(FindingReviewRecord.id))).scalar() or 0
    )
    unassigned_reviews = int(
        _apply_window(
            db.query(func.count(FindingReviewRecord.id)).filter(
                FindingReviewRecord.assigned_to_user_id.is_(None),
                FindingReviewRecord.status.in_(OPEN_REVIEW_STATUSES),
            )
        ).scalar()
        or 0
    )

    counts_by_status = {
        str(status): int(cnt)
        for status, cnt in _apply_window(
            db.query(FindingReviewRecord.status, func.count(FindingReviewRecord.id))
        )
        .group_by(FindingReviewRecord.status)
        .all()
    }
    counts_by_category = {
        str(cat): int(cnt)
        for cat, cnt in _apply_window(
            db.query(FindingReviewRecord.validation_category, func.count(FindingReviewRecord.id))
        )
        .group_by(FindingReviewRecord.validation_category)
        .all()
    }
    counts_by_rule = {
        str(rule): int(cnt)
        for rule, cnt in _apply_window(
            db.query(FindingReviewRecord.rule_id, func.count(FindingReviewRecord.id))
        )
        .group_by(FindingReviewRecord.rule_id)
        .all()
    }
    counts_by_assignee = {
        (str(assignee) if assignee is not None else "unassigned"): int(cnt)
        for assignee, cnt in _apply_window(
            db.query(FindingReviewRecord.assigned_to_user_id, func.count(FindingReviewRecord.id))
        )
        .group_by(FindingReviewRecord.assigned_to_user_id)
        .all()
    }

    reviews = _apply_window(db.query(FindingReviewRecord)).all()
    review_ids = [r.id for r in reviews]
    first_action_by_review: dict[str, datetime] = {}
    if review_ids:
        action_rows = (
            db.query(
                FindingReviewActionRecord.review_id,
                func.min(FindingReviewActionRecord.created_at),
            )
            .filter(
                FindingReviewActionRecord.review_id.in_(review_ids),
                FindingReviewActionRecord.action_type != "CREATED",
            )
            .group_by(FindingReviewActionRecord.review_id)
            .all()
        )
        for rid, min_dt in action_rows:
            utc_dt = _ensure_utc(min_dt)
            if utc_dt is not None:
                first_action_by_review[str(rid)] = utc_dt

    first_action_hours: list[float] = []
    resolution_hours: list[float] = []
    open_ages_hours: list[float] = []

    for review in reviews:
        created = _ensure_utc(review.created_at)
        if created is None:
            continue
        first_act = first_action_by_review.get(review.id)
        if first_act is not None:
            first_action_hours.append(max(0.0, (first_act - created).total_seconds() / 3600.0))
        resolved = _ensure_utc(review.resolved_at)
        if resolved is not None:
            resolution_hours.append(max(0.0, (resolved - created).total_seconds() / 3600.0))
        elif review.status in OPEN_REVIEW_STATUSES:
            open_ages_hours.append(max(0.0, (now - created).total_seconds() / 3600.0))

    avg_first = (
        round(sum(first_action_hours) / len(first_action_hours), 2)
        if first_action_hours
        else None
    )
    avg_res = (
        round(sum(resolution_hours) / len(resolution_hours), 2)
        if resolution_hours
        else None
    )
    med_res = round(float(median(resolution_hours)), 2) if resolution_hours else None
    longest_open = round(max(open_ages_hours), 2) if open_ages_hours else None

    return ReviewAnalyticsResponse(
        project_id=project.id,
        project_name=project.name,
        window_days=window_days,
        total_reviews=total_reviews,
        unassigned_reviews=unassigned_reviews,
        counts_by_status=counts_by_status,
        counts_by_category=counts_by_category,
        counts_by_rule=counts_by_rule,
        counts_by_assignee=counts_by_assignee,
        time_unit="calendar_hours",
        avg_time_to_first_action_hours=avg_first,
        avg_time_to_resolution_hours=avg_res,
        median_time_to_resolution_hours=med_res,
        longest_open_review_hours=longest_open,
    )


def detect_review_bottlenecks(
    db: Session,
    *,
    project: ProjectRecord,
) -> ReviewBottlenecksResponse:
    """Detect transparent operational workflow bottlenecks without ranking employees."""
    reviews = (
        db.query(FindingReviewRecord)
        .filter(FindingReviewRecord.project_id == project.id)
        .order_by(FindingReviewRecord.created_at.asc(), FindingReviewRecord.id.asc())
        .all()
    )
    review_by_id = {r.id: r for r in reviews}
    review_by_val_id = {r.validation_result_id: r for r in reviews if r.validation_result_id}
    review_ids = list(review_by_id.keys())

    action_counts: dict[str, dict[str, int]] = {}
    if review_ids:
        rows = (
            db.query(
                FindingReviewActionRecord.review_id,
                FindingReviewActionRecord.action_type,
                func.count(FindingReviewActionRecord.id),
            )
            .filter(FindingReviewActionRecord.review_id.in_(review_ids))
            .group_by(FindingReviewActionRecord.review_id, FindingReviewActionRecord.action_type)
            .all()
        )
        for rid, act_type, cnt in rows:
            action_counts.setdefault(str(rid), {})[str(act_type)] = int(cnt)

    items: list[ReviewBottleneckItem] = []

    for review in reviews:
        counts = action_counts.get(review.id, {})
        if review.status in OPEN_REVIEW_STATUSES and review.assigned_to_user_id is None:
            items.append(
                ReviewBottleneckItem(
                    bottleneck_type="UNASSIGNED_OPEN_REVIEW",
                    review_id=review.id,
                    rule_id=review.rule_id,
                    status=review.status,
                    detail="Open finding review has no assigned engineer.",
                )
            )
        if review.status == "OPEN" and sum(
            cnt for k, cnt in counts.items() if k != "CREATED"
        ) == 0:
            items.append(
                ReviewBottleneckItem(
                    bottleneck_type="AWAITING_FIRST_ACTION",
                    review_id=review.id,
                    rule_id=review.rule_id,
                    status=review.status,
                    detail="Finding review is still OPEN with no engineering action recorded.",
                )
            )
        reopen_count = counts.get("REOPEN", 0)
        if reopen_count >= 2 or (review.status == "REOPENED" and reopen_count >= 1):
            items.append(
                ReviewBottleneckItem(
                    bottleneck_type="REPEATEDLY_REOPENED",
                    review_id=review.id,
                    rule_id=review.rule_id,
                    status=review.status,
                    detail=f"Finding review has been reopened {reopen_count} time(s).",
                )
            )
        correction_count = counts.get("REQUEST_CORRECTION", 0)
        if correction_count >= 2:
            items.append(
                ReviewBottleneckItem(
                    bottleneck_type="REPEATED_CORRECTION_REQUESTS",
                    review_id=review.id,
                    rule_id=review.rule_id,
                    status=review.status,
                    detail=f"Correction requested {correction_count} time(s) on this finding.",
                )
            )

    high_risks = (
        db.query(ProjectRiskRecord)
        .filter(
            ProjectRiskRecord.project_id == project.id,
            ProjectRiskRecord.effective_priority.in_(["CRITICAL", "HIGH"]),
            ProjectRiskRecord.status.notin_(["RESOLVED", "CLOSED"]),
        )
        .all()
    )
    for risk in high_risks:
        linked = review_by_id.get(risk.finding_review_id or "") or review_by_val_id.get(
            risk.validation_result_id or ""
        )
        if linked is not None and linked.status in OPEN_REVIEW_STATUSES:
            items.append(
                ReviewBottleneckItem(
                    bottleneck_type="HIGH_PRIORITY_RISK_AWAITING_REVIEW",
                    review_id=linked.id,
                    rule_id=linked.rule_id,
                    status=linked.status,
                    detail=(
                        f"{risk.effective_priority} priority risk '{risk.title}' is linked to "
                        f"an unresolved review ({linked.status})."
                    ),
                )
            )

    return ReviewBottlenecksResponse(
        project_id=project.id,
        total_bottlenecks=len(items),
        items=items,
    )
