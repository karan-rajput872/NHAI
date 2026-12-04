"""Stage 3 service for deterministic highway entity extraction and persistence."""

from collections import Counter
from datetime import datetime, timezone
import logging
import math
from sqlalchemy import asc, delete, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.extraction.normalizers import EntityCandidate
from app.extraction.table_extractor import TableRecordInput, extract_entities_from_tables
from app.extraction.text_extractor import extract_entities_from_page_text
from app.models.document import DocumentRecord
from app.models.extracted_entity import ExtractedEntityRecord
from app.models.page import DocumentPageRecord
from app.models.table import DocumentTableRecord
from app.schemas.extraction import (
    EntityExtractionStatus,
    EntityType,
    ExtractedEntityResponse,
    ExtractionListResponse,
    ExtractionRunResponse,
    ExtractionRunStatus,
    ExtractionSummaryResponse,
)
from app.services.document_service import (
    DatabaseOperationError,
    DocumentNotFoundError,
    validate_uuid,
)

logger = logging.getLogger(__name__)


def _get_document_or_raise(db: Session, document_id: str) -> DocumentRecord:
    normalized_id = validate_uuid(document_id)
    doc = db.get(DocumentRecord, normalized_id)
    if doc is None:
        raise DocumentNotFoundError("Document not found.")
    return doc


def _deduplicate_candidates(candidates: list[EntityCandidate]) -> list[EntityCandidate]:
    seen: set[tuple] = set()
    unique: list[EntityCandidate] = []
    for c in candidates:
        key = (
            c.entity_type,
            c.field_name,
            c.raw_value,
            c.page_number,
            c.source_table_id,
            c.source_row_index,
        )
        if key not in seen:
            seen.add(key)
            unique.append(c)
    return unique


def run_document_extraction(db: Session, document_id: str) -> ExtractionRunResponse:
    """Extract structured highway entities from persisted pages and tables idempotently."""
    doc = _get_document_or_raise(db, document_id)

    pages = (
        db.execute(
            select(DocumentPageRecord)
            .where(DocumentPageRecord.document_id == doc.id)
            .order_by(asc(DocumentPageRecord.page_number))
        )
        .scalars()
        .all()
    )
    tables = (
        db.execute(
            select(DocumentTableRecord)
            .where(DocumentTableRecord.document_id == doc.id)
            .order_by(asc(DocumentTableRecord.page_number), asc(DocumentTableRecord.table_index))
        )
        .scalars()
        .all()
    )

    warnings: list[str] = []
    candidates: list[EntityCandidate] = []
    pages_needing_ocr = sum(1 for p in pages if p.needs_ocr)

    for page in pages:
        if page.extraction_status == "failed":
            warnings.append(f"Page {page.page_number} text extraction previously failed.")
            continue
        if page.extracted_text:
            layout_meta = getattr(page, "layout_metadata", None) or {}
            body_text = layout_meta.get("filtered_body_text") or page.extracted_text
            page_cands = extract_entities_from_page_text(
                page_number=page.page_number,
                text=body_text,
            )
            if page.extraction_method == "pymupdf+tesseract":
                ocr_conf = layout_meta.get("ocr_confidence")
                for c in page_cands:
                    c.extraction_method = "ocr_regex_text"
                    attrs = dict(c.attributes or {})
                    attrs["ocr_derived"] = True
                    if ocr_conf is not None:
                        attrs["ocr_confidence"] = float(ocr_conf)
                        c.confidence = round(min(c.confidence, float(ocr_conf)), 4)
                    c.attributes = attrs
            candidates.extend(page_cands)

            for reg in layout_meta.get("ocr_regions") or []:
                reg_text = (reg.get("text") or "").strip()
                if not reg_text:
                    continue
                reg_cands = extract_entities_from_page_text(
                    page_number=page.page_number,
                    text=reg_text,
                )
                reg_conf = reg.get("confidence")
                for c in reg_cands:
                    c.extraction_method = "ocr_region_text"
                    attrs = dict(c.attributes or {})
                    attrs["ocr_derived"] = True
                    if reg.get("bbox") is not None:
                        attrs["ocr_bbox"] = reg["bbox"]
                    if reg_conf is not None:
                        attrs["ocr_confidence"] = float(reg_conf)
                        c.confidence = round(min(c.confidence, float(reg_conf)), 4)
                    c.attributes = attrs
                candidates.extend(reg_cands)

    if tables:
        table_inputs = [
            TableRecordInput(
                id=tbl.id,
                page_number=tbl.page_number,
                column_count=tbl.column_count,
                table_data=tbl.table_data,
            )
            for tbl in tables
        ]
        candidates.extend(extract_entities_from_tables(table_inputs))

    candidates = _deduplicate_candidates(candidates)
    if pages_needing_ocr > 0:
        warnings.append(
            f"{pages_needing_ocr} page(s) require OCR; scanned content was not extracted."
        )

    now = datetime.now(timezone.utc)
    records = [
        ExtractedEntityRecord(
            document_id=doc.id,
            entity_type=c.entity_type,
            entity_subtype=c.entity_subtype,
            field_name=c.field_name,
            raw_value=c.raw_value,
            normalized_value=c.normalized_value,
            normalized_unit=c.normalized_unit,
            attributes=c.attributes,
            page_number=c.page_number,
            source_table_id=c.source_table_id,
            source_row_index=c.source_row_index,
            source_text=c.source_text,
            extraction_method=c.extraction_method,
            confidence=c.confidence,
            extraction_status=c.extraction_status,
            created_at=now,
            updated_at=now,
        )
        for c in candidates
    ]

    try:
        # Transaction-safe idempotent replacement: rollback preserves previous entities on failure.
        db.execute(
            delete(ExtractedEntityRecord).where(
                ExtractedEntityRecord.document_id == doc.id
            )
        )
        if records:
            db.add_all(records)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database error persisting extracted entities for document_id=%s", doc.id)
        raise DatabaseOperationError("Failed to persist extracted entities.") from exc

    type_counts = dict(Counter(c.entity_type for c in candidates))
    status_counts = dict(Counter(c.extraction_status for c in candidates))

    if len(candidates) == 0:
        if pages_needing_ocr > 0 and pages_needing_ocr == len(pages):
            overall_status = ExtractionRunStatus.NEEDS_OCR
        else:
            overall_status = ExtractionRunStatus.NOT_FOUND
    elif pages_needing_ocr > 0 or status_counts.get("ambiguous", 0) > 0 or status_counts.get("partial", 0) > 0:
        overall_status = ExtractionRunStatus.PARTIAL
    else:
        overall_status = ExtractionRunStatus.COMPLETED

    return ExtractionRunResponse(
        document_id=doc.id,
        original_filename=doc.original_filename,
        overall_status=overall_status,
        total_entities_extracted=len(candidates),
        counts_by_type=type_counts,
        counts_by_status=status_counts,
        pages_inspected=len(pages),
        tables_inspected=len(tables),
        pages_needing_ocr=pages_needing_ocr,
        warnings=warnings,
        extracted_at=now,
    )


def list_extracted_entities(
    db: Session,
    document_id: str,
    page: int,
    page_size: int,
    entity_type: EntityType | None = None,
    extraction_status: EntityExtractionStatus | None = None,
    page_number: int | None = None,
) -> ExtractionListResponse:
    """Return paginated, filtered extracted entities for a document."""
    doc = _get_document_or_raise(db, document_id)

    filters = [ExtractedEntityRecord.document_id == doc.id]
    if entity_type is not None:
        filters.append(ExtractedEntityRecord.entity_type == entity_type.value)
    if extraction_status is not None:
        filters.append(ExtractedEntityRecord.extraction_status == extraction_status.value)
    if page_number is not None:
        filters.append(ExtractedEntityRecord.page_number == page_number)

    total_records = db.execute(
        select(func.count(ExtractedEntityRecord.id)).where(*filters)
    ).scalar_one()

    rows = (
        db.execute(
            select(ExtractedEntityRecord)
            .where(*filters)
            .order_by(
                asc(ExtractedEntityRecord.page_number),
                asc(ExtractedEntityRecord.entity_type),
                asc(ExtractedEntityRecord.id),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )

    total_pages = max(1, math.ceil(total_records / page_size)) if total_records > 0 else 0
    return ExtractionListResponse(
        document_id=doc.id,
        original_filename=doc.original_filename,
        items=[ExtractedEntityResponse.model_validate(r) for r in rows],
        total_records=total_records,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def get_extracted_entity(
    db: Session,
    document_id: str,
    entity_id: str,
) -> ExtractedEntityResponse:
    """Return a single extracted entity verifying document ownership."""
    doc = _get_document_or_raise(db, document_id)
    normalized_entity_id = validate_uuid(entity_id)

    entity = db.execute(
        select(ExtractedEntityRecord).where(
            ExtractedEntityRecord.id == normalized_entity_id,
            ExtractedEntityRecord.document_id == doc.id,
        )
    ).scalar_one_or_none()
    if entity is None:
        raise DocumentNotFoundError("Extracted entity not found for this document.")

    return ExtractedEntityResponse.model_validate(entity)


def get_extraction_summary(
    db: Session,
    document_id: str,
) -> ExtractionSummaryResponse:
    """Return aggregated entity counts and status summary for a document."""
    doc = _get_document_or_raise(db, document_id)

    rows = (
        db.execute(
            select(
                ExtractedEntityRecord.entity_type,
                ExtractedEntityRecord.extraction_status,
                ExtractedEntityRecord.updated_at,
            ).where(ExtractedEntityRecord.document_id == doc.id)
        )
        .all()
    )

    pages_needing_ocr = db.execute(
        select(func.count(DocumentPageRecord.id)).where(
            DocumentPageRecord.document_id == doc.id,
            DocumentPageRecord.needs_ocr.is_(True),
        )
    ).scalar_one()

    total_pages = db.execute(
        select(func.count(DocumentPageRecord.id)).where(
            DocumentPageRecord.document_id == doc.id
        )
    ).scalar_one()

    counts_by_type = dict(Counter(r[0] for r in rows))
    counts_by_status = dict(Counter(r[1] for r in rows))
    last_extracted_at = max((r[2] for r in rows), default=None)

    if len(rows) == 0:
        if total_pages > 0 and pages_needing_ocr == total_pages:
            overall_status = ExtractionRunStatus.NEEDS_OCR
        else:
            overall_status = ExtractionRunStatus.NOT_FOUND
    elif pages_needing_ocr > 0 or counts_by_status.get("ambiguous", 0) > 0 or counts_by_status.get("partial", 0) > 0:
        overall_status = ExtractionRunStatus.PARTIAL
    else:
        overall_status = ExtractionRunStatus.COMPLETED

    return ExtractionSummaryResponse(
        document_id=doc.id,
        original_filename=doc.original_filename,
        total_entities=len(rows),
        counts_by_type=counts_by_type,
        counts_by_status=counts_by_status,
        pages_needing_ocr=pages_needing_ocr,
        overall_status=overall_status,
        last_extracted_at=last_extracted_at,
    )
