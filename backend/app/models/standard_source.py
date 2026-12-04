"""SQLAlchemy ORM model for versioned engineering standards and technical sources."""

from datetime import datetime, timezone
import uuid
from sqlalchemy import JSON, DateTime, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


def utc_now() -> datetime:
    """Return current UTC timestamp."""
    return datetime.now(timezone.utc)


class StandardSourceRecord(Base):
    """Persistent versioned register of engineering standards and project specifications."""

    __tablename__ = "standards_sources"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    source_code: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
        unique=True,
        index=True,
    )
    authority: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
    )
    document_title: Mapped[str] = mapped_column(String(300), nullable=False)
    document_code: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
        index=True,
    )
    edition: Mapped[str | None] = mapped_column(String(64), nullable=True)
    revision: Mapped[str | None] = mapped_column(String(64), nullable=True)
    publication_year: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        index=True,
    )
    clause_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    page_reference: Mapped[str | None] = mapped_column(String(64), nullable=True)
    requirement_summary: Mapped[str] = mapped_column(Text, nullable=False)
    source_uri: Mapped[str | None] = mapped_column(String(500), nullable=True)
    source_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="SOURCE_UNVERIFIED",
        index=True,
    )
    applicability_conditions: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    effective_from: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    effective_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    verified_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    verification_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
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

    __table_args__ = (
        Index("ix_standards_code_edition", "document_code", "edition"),
    )
