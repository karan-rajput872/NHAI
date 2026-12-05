"""SQLAlchemy ORM models for Phase J engineering intelligence, risk register, trends, and explanations."""

from datetime import datetime, timezone
import uuid
from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    event,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utc_now() -> datetime:
    """Return current UTC timestamp."""
    return datetime.now(timezone.utc)


class ProjectRiskRecord(Base):
    """Persistent project-level operational risk register entry."""

    __tablename__ = "project_risks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    finding_review_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("finding_reviews.id", ondelete="SET NULL"), nullable=True, index=True
    )
    validation_result_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("validation_results.id", ondelete="SET NULL"), nullable=True, index=True
    )
    primary_document_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("documents.id", ondelete="SET NULL"), nullable=True, index=True
    )
    risk_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    risk_category: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="OPEN", index=True)
    system_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    system_priority: Mapped[str] = mapped_column(String(24), nullable=False, default="UNASSESSED", index=True)
    human_priority_override: Mapped[str | None] = mapped_column(String(24), nullable=True)
    effective_priority: Mapped[str] = mapped_column(String(24), nullable=False, default="UNASSESSED", index=True)
    risk_model_version: Mapped[str] = mapped_column(String(32), nullable=False)
    evidence_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    assigned_to_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    target_due_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    mitigation_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    source_finding_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    source_document_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    source_references: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    first_detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    last_detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    last_assessed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    assessments = relationship(
        "RiskAssessmentRecord",
        back_populates="risk",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="RiskAssessmentRecord.assessed_at",
    )
    actions = relationship(
        "RiskActionRecord",
        back_populates="risk",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="RiskActionRecord.created_at",
    )

    __table_args__ = (
        UniqueConstraint("project_id", "risk_fingerprint", name="uq_project_risks_project_fingerprint"),
        Index("ix_project_risks_project_status", "project_id", "status"),
        Index("ix_project_risks_project_priority", "project_id", "effective_priority"),
        Index("ix_project_risks_project_category", "project_id", "risk_category"),
    )


class RiskAssessmentRecord(Base):
    """Immutable historical snapshot of a risk prioritization assessment."""

    __tablename__ = "risk_assessments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    risk_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("project_risks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    risk_model_version: Mapped[str] = mapped_column(String(32), nullable=False)
    risk_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    risk_level: Mapped[str] = mapped_column(String(24), nullable=False)
    severity_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    impact_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    recurrence_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    confidence_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    scope_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    review_state_at_assessment: Mapped[str | None] = mapped_column(String(32), nullable=True)
    human_override_at_assessment: Mapped[str | None] = mapped_column(String(24), nullable=True)
    calculation_explanation: Mapped[dict] = mapped_column(JSON, nullable=False)
    source_finding_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    source_document_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    assessed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, index=True
    )

    risk = relationship("ProjectRiskRecord", back_populates="assessments")


class RiskActionRecord(Base):
    """Append-only audit trail for risk lifecycle, assignment, and priority overrides."""

    __tablename__ = "risk_actions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    risk_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("project_risks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    actor_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    action_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    previous_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    new_status: Mapped[str] = mapped_column(String(32), nullable=False)
    previous_priority: Mapped[str | None] = mapped_column(String(24), nullable=True)
    new_priority: Mapped[str | None] = mapped_column(String(24), nullable=True)
    previous_assignee_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    new_assignee_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    justification: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, index=True
    )

    risk = relationship("ProjectRiskRecord", back_populates="actions")


class RiskCorrelationGroupRecord(Base):
    """Conservative cross-document risk correlation group."""

    __tablename__ = "risk_correlation_groups"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    correlation_key: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    match_classification: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    algorithm_version: Mapped[str] = mapped_column(String(32), nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    matching_dimensions: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    matching_rationale: Mapped[str] = mapped_column(Text, nullable=False)
    related_risk_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    related_finding_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    source_document_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    first_observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    last_observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class RiskTrendEventRecord(Base):
    """Historical risk trend event emitted across assessments and lifecycle changes."""

    __tablename__ = "risk_trend_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    risk_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("project_risks.id", ondelete="SET NULL"), nullable=True, index=True
    )
    event_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    risk_model_version: Mapped[str] = mapped_column(String(32), nullable=False)
    previous_level: Mapped[str | None] = mapped_column(String(24), nullable=True)
    new_level: Mapped[str | None] = mapped_column(String(24), nullable=True)
    previous_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    new_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    details: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, index=True
    )


class RiskExplanationRecord(Base):
    """Evidence-grounded engineering explanation (AI or deterministic fallback) with human approval."""

    __tablename__ = "risk_explanations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    risk_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("project_risks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    is_ai_generated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    approval_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="PENDING_APPROVAL", index=True
    )
    explanation_text: Mapped[str] = mapped_column(Text, nullable=False)
    structured_context: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approval_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


@event.listens_for(RiskAssessmentRecord, "before_update")
@event.listens_for(RiskActionRecord, "before_update")
@event.listens_for(RiskTrendEventRecord, "before_update")
def _prevent_append_only_update(_mapper, _connection, target) -> None:
    raise RuntimeError(f"{type(target).__name__} is append-only and cannot be updated.")
