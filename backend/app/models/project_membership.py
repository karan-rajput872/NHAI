"""SQLAlchemy ORM model for explicit project-level reviewer/contributor memberships."""

from datetime import datetime, timezone
import uuid
from sqlalchemy import DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

MEMBERSHIP_ROLES = ("REVIEWER", "CONTRIBUTOR")


def utc_now() -> datetime:
    """Return current UTC timestamp."""
    return datetime.now(timezone.utc)


class ProjectMembershipRecord(Base):
    """Explicit project-level access grant for reviewers and collaborators."""

    __tablename__ = "project_memberships"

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
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    membership_role: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="REVIEWER",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    __table_args__ = (
        UniqueConstraint(
            "project_id",
            "user_id",
            name="uq_project_memberships_project_user",
        ),
        Index("ix_project_memberships_user_project", "user_id", "project_id"),
    )
