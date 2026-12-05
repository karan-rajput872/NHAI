"""SQLAlchemy ORM models for Phase I engineering finding reviews and append-only audit actions."""

from datetime import datetime, timezone
import uuid
from sqlalchemy import (
    JSON,
    DateTime,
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


class FindingReviewRecord(Base):
    """Durable project-scoped review record anchored to a finding fingerprint and evidence snapshot."""

    __tablename__ = "finding_reviews"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    project_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    primary_document_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    validation_result_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("validation_results.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    finding_fingerprint: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
    )
    rule_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    rule_version: Mapped[str] = mapped_column(String(32), nullable=False)
    validation_category: Mapped[str] = mapped_column(
        String(48),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="OPEN",
        index=True,
    )
    latest_decision: Mapped[str | None] = mapped_column(String(32), nullable=True)
    assigned_to_user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_by_user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    target_due_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    finding_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
    )
    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    actions = relationship(
        "FindingReviewActionRecord",
        back_populates="review",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="FindingReviewActionRecord.created_at",
    )

    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "finding_fingerprint",
            name="uq_finding_reviews_project_fingerprint",
        ),
        Index("ix_finding_reviews_project_status", "project_id", "status"),
        Index("ix_finding_reviews_assignee_status", "assigned_to_user_id", "status"),
        Index("ix_finding_reviews_project_category", "project_id", "validation_category"),
    )


class FindingReviewActionRecord(Base):
    """Append-only audit trail of review decisions, state transitions, and assignments."""

    __tablename__ = "finding_review_actions"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    review_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("finding_reviews.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    actor_user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    action_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    previous_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    new_status: Mapped[str] = mapped_column(String(32), nullable=False)
    decision: Mapped[str | None] = mapped_column(String(32), nullable=True)
    justification: Mapped[str | None] = mapped_column(Text, nullable=True)
    previous_assignee_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    new_assignee_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    evidence_references: Mapped[dict | list | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        index=True,
    )

    review = relationship("FindingReviewRecord", back_populates="actions")


@event.listens_for(FindingReviewActionRecord, "before_update")
def _prevent_review_action_update(_mapper, _connection, _target) -> None:
    """Enforce ORM-level append-only immutability for historical review actions."""
    raise RuntimeError("FindingReviewActionRecord is append-only and cannot be updated.")


@event.listens_for(FindingReviewActionRecord, "before_delete")
def _prevent_review_action_delete(_mapper, _connection, _target) -> None:
    """Enforce ORM-level append-only immutability against direct ORM deletion."""
    raise RuntimeError("FindingReviewActionRecord is append-only and cannot be deleted.")
