"""SQLAlchemy ORM model for structured highway engineering entities."""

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


class ExtractedEntityRecord(Base):
    """Persisted structured highway engineering entity with full provenance."""

    __tablename__ = "extracted_entities"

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
    entity_type: Mapped[str] = mapped_column(
        String(48),
        nullable=False,
        index=True,
    )
    entity_subtype: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        index=True,
    )
    field_name: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
        index=True,
    )
    raw_value: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    normalized_unit: Mapped[str | None] = mapped_column(String(48), nullable=True)
    attributes: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    page_number: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        index=True,
    )
    source_table_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("document_tables.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    source_row_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_text: Mapped[str] = mapped_column(Text, nullable=False)
    extraction_method: Mapped[str] = mapped_column(String(64), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    extraction_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="extracted",
    )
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

    document = relationship("DocumentRecord", back_populates="extracted_entities")

    __table_args__ = (
        Index("ix_extracted_entities_doc_type", "document_id", "entity_type"),
        Index("ix_extracted_entities_doc_page", "document_id", "page_number"),
    )
