"""SQLAlchemy ORM model for uploaded DPR documents."""

from datetime import datetime, timezone
import uuid
from sqlalchemy import JSON, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utc_now() -> datetime:
    """Return current UTC timestamp."""
    return datetime.now(timezone.utc)


class DocumentRecord(Base):
    """Persistent metadata and processing status for an uploaded DPR PDF."""

    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    project_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("projects.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    owner_user_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    original_filename: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        index=True,
    )
    storage_filename: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        unique=True,
    )
    document_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="other",
        index=True,
    )
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    page_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_characters: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    table_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    warning_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="uploaded",
        index=True,
    )
    extraction_method: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="pymupdf+pdfplumber",
    )
    extraction_summary: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )
    processed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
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

    project = relationship("ProjectRecord", back_populates="documents")
    pages = relationship(
        "DocumentPageRecord",
        back_populates="document",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="DocumentPageRecord.page_number",
    )
    tables = relationship(
        "DocumentTableRecord",
        back_populates="document",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="(DocumentTableRecord.page_number, DocumentTableRecord.table_index)",
    )
    extracted_entities = relationship(
        "ExtractedEntityRecord",
        back_populates="document",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="(ExtractedEntityRecord.page_number, ExtractedEntityRecord.entity_type)",
    )
    validation_results = relationship(
        "ValidationResultRecord",
        back_populates="document",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="(ValidationResultRecord.validation_category, ValidationResultRecord.rule_id)",
    )
    review_observations = relationship(
        "ReviewObservationRecord",
        back_populates="document",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="(ReviewObservationRecord.severity, ReviewObservationRecord.rule_id)",
    )

    __table_args__ = (
        Index("ix_documents_uploaded_at", "uploaded_at"),
    )
