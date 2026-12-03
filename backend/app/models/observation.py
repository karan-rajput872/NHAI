"""SQLAlchemy ORM models for Stage 5 review observations and evidence records."""

from datetime import datetime, timezone
import uuid
from sqlalchemy import (
    JSON,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utc_now() -> datetime:
    """Return current UTC timestamp."""
    return datetime.now(timezone.utc)


class ReviewObservationRecord(Base):
    """Persistent engineering review observation derived from validation results."""

    __tablename__ = "review_observations"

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
    validation_result_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("validation_results.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    observation_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    observation_category: Mapped[str] = mapped_column(
        String(48),
        nullable=False,
        index=True,
    )
    severity: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    observation_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="PENDING_REVIEW",
        index=True,
    )
    suggested_action: Mapped[str] = mapped_column(Text, nullable=False)
    technical_basis: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    rule_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    rule_version: Mapped[str] = mapped_column(String(32), nullable=False)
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
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    reviewer_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    attributes: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    document = relationship("DocumentRecord", back_populates="review_observations")
    evidences = relationship(
        "ObservationEvidenceRecord",
        back_populates="observation",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="(ObservationEvidenceRecord.document_id, ObservationEvidenceRecord.page_number)",
    )

    __table_args__ = (
        Index("ix_obs_doc_severity", "document_id", "severity"),
        Index("ix_obs_doc_status", "document_id", "observation_status"),
        Index("ix_obs_doc_cat", "document_id", "observation_category"),
    )


class ObservationEvidenceRecord(Base):
    """Structured source evidence linking an observation to documents, pages, tables, and entities."""

    __tablename__ = "observation_evidences"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    observation_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("review_observations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    validation_result_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("validation_results.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    source_entity_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("extracted_entities.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    document_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    document_name: Mapped[str] = mapped_column(String(255), nullable=False)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_table_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("document_tables.id", ondelete="SET NULL"),
        nullable=True,
    )
    source_row_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    evidence_type: Mapped[str] = mapped_column(String(48), nullable=False)
    field_name: Mapped[str] = mapped_column(String(128), nullable=False)
    raw_value: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    normalized_unit: Mapped[str | None] = mapped_column(String(48), nullable=True)
    source_text: Mapped[str] = mapped_column(Text, nullable=False)
    extraction_method: Mapped[str] = mapped_column(String(64), nullable=False)
    extraction_confidence: Mapped[float] = mapped_column(Float, nullable=False)
    evidence_role: Mapped[str] = mapped_column(String(32), nullable=False)

    observation = relationship("ReviewObservationRecord", back_populates="evidences")
