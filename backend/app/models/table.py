"""SQLAlchemy ORM model for extracted PDF tables."""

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
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def utc_now() -> datetime:
    """Return current UTC timestamp."""
    return datetime.now(timezone.utc)


class DocumentTableRecord(Base):
    """Persistent structured table extracted from a PDF page."""

    __tablename__ = "document_tables"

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
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    table_index: Mapped[int] = mapped_column(Integer, nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    column_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    table_data: Mapped[dict] = mapped_column(JSON, nullable=False)
    extraction_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="completed",
    )
    extraction_method: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="pdfplumber",
    )
    extracted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    document = relationship("DocumentRecord", back_populates="tables")

    __table_args__ = (
        UniqueConstraint(
            "document_id",
            "page_number",
            "table_index",
            name="uq_document_tables_doc_page_idx",
        ),
        Index("ix_document_tables_doc_page", "document_id", "page_number"),
    )
