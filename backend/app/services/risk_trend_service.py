"""Historical risk trend query service (Phase J)."""

from __future__ import annotations

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.project import ProjectRecord
from app.models.risk_intelligence import RiskTrendEventRecord
from app.schemas.risk import RiskTrendEventResponse, RiskTrendsResponse


def get_project_risk_trends(
    db: Session,
    *,
    project: ProjectRecord,
    event_type: str | None = None,
    model_version: str | None = None,
    limit: int = 200,
) -> RiskTrendsResponse:
    """Return historical risk trend events, baseline timestamp, and model versions observed."""
    base_query = db.query(RiskTrendEventRecord).filter(
        RiskTrendEventRecord.project_id == project.id
    )
    baseline_at = (
        db.query(func.min(RiskTrendEventRecord.recorded_at))
        .filter(RiskTrendEventRecord.project_id == project.id)
        .scalar()
    )

    filtered = base_query
    if event_type:
        filtered = filtered.filter(
            RiskTrendEventRecord.event_type == event_type.strip().upper()
        )
    if model_version:
        filtered = filtered.filter(
            RiskTrendEventRecord.risk_model_version == model_version.strip()
        )

    events = (
        filtered.order_by(RiskTrendEventRecord.recorded_at.asc(), RiskTrendEventRecord.id.asc())
        .limit(limit)
        .all()
    )

    counts_by_event_type = {
        str(et): int(cnt)
        for et, cnt in filtered.with_entities(
            RiskTrendEventRecord.event_type, func.count(RiskTrendEventRecord.id)
        )
        .group_by(RiskTrendEventRecord.event_type)
        .all()
    }
    versions_observed = sorted(
        {
            str(v[0])
            for v in base_query.with_entities(RiskTrendEventRecord.risk_model_version)
            .distinct()
            .all()
            if v[0]
        }
    )

    return RiskTrendsResponse(
        project_id=project.id,
        baseline_at=baseline_at,
        total_events=len(events),
        counts_by_event_type=counts_by_event_type,
        model_versions_observed=versions_observed,
        events=[RiskTrendEventResponse.model_validate(e) for e in events],
    )
