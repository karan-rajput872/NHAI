"""SQLAlchemy ORM model for Stage 4 cross-document and engineering validation results."""

from datetime import datetime, timezone
import uuid
from sqlalchemy import JSON, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utc_now() -> datetime:
    """Return current UTC timestamp."""
    return datetime.now(timezone.utc)


class ValidationResultRecord(Base):
    """Persistent rule evaluation outcome linked to source extracted entities."""

    __tablename__ = "validation_results"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    document_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    project_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("projects.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    rule_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    rule_name: Mapped[str] = mapped_column(String(160), nullable=False)
    validation_category: Mapped[str] = mapped_column(
        String(48),
        nullable=False,
        index=True,
    )
    validation_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        index=True,
    )
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    expected_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    observed_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    difference: Mapped[str | None] = mapped_column(Text, nullable=True)
    tolerance: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_entity_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    source_references: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    rule_version: Mapped[str] = mapped_column(String(32), nullable=False, default="1.0.0")
    evaluated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )
    attributes: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    document = relationship("DocumentRecord", back_populates="validation_results")

    __table_args__ = (
        Index("ix_validation_results_doc_cat", "document_id", "validation_category"),
        Index("ix_validation_results_doc_status", "document_id", "validation_status"),
        Index("ix_validation_results_doc_rule", "document_id", "rule_id"),
    )
