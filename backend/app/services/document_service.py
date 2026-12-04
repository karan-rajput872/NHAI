"""Persistent DPR document ingestion, querying, and deletion service."""

from datetime import datetime, timezone
import gc
import logging
import math
import mmap
from pathlib import Path
import uuid
from sqlalchemy import asc, desc, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.document_processing.ocr_engine import OcrEngine, OcrSettings, TesseractOcrEngine
from app.document_processing.pdf_processor import (
    ExtractedPageData,
    InvalidFileError,
    PDFProcessingError,
    extract_pages_from_path,
    validate_filename_and_mime,
    validate_upload_metadata,
)
import pymupdf
from app.document_processing.table_extractor import (
    TableExtractionSummary,
    extract_tables_from_path,
)
from app.models.document import DocumentRecord
from app.models.page import DocumentPageRecord
from app.models.table import DocumentTableRecord
from app.schemas.document import (
    DocumentDeleteResponse,
    DocumentDetailResponse,
    DocumentListItem,
    DocumentListResponse,
    DocumentStatus,
    DocumentStatusResponse,
    DocumentType,
    DocumentUploadResponse,
    ExtractionSummary,
)
from app.schemas.page import PageDetailResponse, PageListResponse, PageSummary
from app.schemas.table import TableDataPayload, TableItem, TableListResponse
from app.services.storage_service import (
    delete_stored_file,
    generate_storage_filename,
    save_upload_bytes,
    save_upload_from_path,
)

logger = logging.getLogger(__name__)


class DocumentNotFoundError(LookupError):
    """Raised when a document or page does not exist."""


class InvalidIdentifierError(ValueError):
    """Raised when a supplied document UUID is malformed."""


class DatabaseOperationError(RuntimeError):
    """Raised when a database transaction fails."""


class StorageDeletionError(RuntimeError):
    """Raised when deleting a stored file from disk fails."""


def validate_uuid(document_id: str) -> str:
    """Validate and normalize a UUID string."""
    try:
        parsed = uuid.UUID(document_id)
        return str(parsed)
    except ValueError as exc:
        raise InvalidIdentifierError("Invalid document ID format.") from exc


def _validate_pdf_file_structure(pdf_path: Path | None, file_bytes: bytes | None, safe_name: str) -> None:
    """Validate PDF readability, encryption, and non-empty page count."""
    try:
        if pdf_path is not None:
            with pdf_path.open("rb") as fp:
                with mmap.mmap(fp.fileno(), 0, access=mmap.ACCESS_READ) as mm:
                    mv = memoryview(mm)
                    doc = None
                    try:
                        doc = pymupdf.open(stream=mv, filetype="pdf")
                        if doc.needs_pass:
                            raise InvalidFileError(
                                "Encrypted or password-protected PDFs are not supported."
                            )
                        if doc.page_count == 0:
                            raise InvalidFileError("PDF document contains no pages.")
                    finally:
                        if doc is not None:
                            doc.close()
                        del doc
                        gc.collect()
                        mv.release()
                        del mv
        else:
            with pymupdf.open(stream=file_bytes, filetype="pdf") as doc:
                if doc.needs_pass:
                    raise InvalidFileError(
                        "Encrypted or password-protected PDFs are not supported."
                    )
                if doc.page_count == 0:
                    raise InvalidFileError("PDF document contains no pages.")
    except InvalidFileError:
        raise
    except (pymupdf.FileDataError, RuntimeError, ValueError):
        raise PDFProcessingError(
            f"Unable to read PDF '{safe_name}'. The file may be corrupted or malformed."
        ) from None


def _extract_and_persist(
    db: Session,
    document_id: str,
    storage_filename: str,
    stored_path: Path,
    safe_name: str,
    normalized_mime: str,
    file_size_bytes: int,
    document_type: DocumentType,
    storage_dir: Path,
    ocr_engine: OcrEngine | None = None,
    ocr_min_text_chars: int = 20,
    owner_user_id: str | None = None,
    project_id: str | None = None,
) -> DocumentUploadResponse:
    """Extract pages and tables from stored_path and persist to SQLite atomically."""
    uploaded_at = datetime.now(timezone.utc)
    try:
        extracted_pages: list[ExtractedPageData] = extract_pages_from_path(
            stored_path,
            safe_name,
            ocr_engine=ocr_engine,
            ocr_min_text_chars=ocr_min_text_chars,
        )

        warnings: list[str] = []
        table_summary = TableExtractionSummary(pages_inspected=len(extracted_pages))
        try:
            table_summary = extract_tables_from_path(stored_path)
            warnings.extend(table_summary.warnings)
        except Exception:
            logger.warning(
                "Table extraction failed for document_id=%s",
                document_id,
            )
            table_summary.pages_with_errors = len(extracted_pages)
            warnings.append(
                "Table extraction failed; page text extraction was preserved."
            )

        pages_with_text = sum(1 for p in extracted_pages if not p.is_empty_text)
        empty_text_pages = sum(1 for p in extracted_pages if p.is_empty_text)
        potentially_scanned_pages = sum(1 for p in extracted_pages if p.needs_ocr)
        failed_text_pages = sum(
            1 for p in extracted_pages if p.extraction_status == "failed"
        )

        if failed_text_pages > 0:
            warnings.append(
                f"Text extraction failed on {failed_text_pages} page(s)."
            )
        if potentially_scanned_pages > 0:
            warnings.append(
                f"{potentially_scanned_pages} page(s) contain images with no extractable text and may require OCR."
            )

        ocr_used = any(p.ocr_applied for p in extracted_pages)
        doc_extraction_method = (
            "pymupdf+pdfplumber+tesseract" if ocr_used else "pymupdf+pdfplumber"
        )

        total_chars = sum(p.char_count for p in extracted_pages)
        total_tables = len(table_summary.tables)
        processed_at = datetime.now(timezone.utc)

        final_status = (
            DocumentStatus.COMPLETED_WITH_WARNINGS
            if warnings
            else DocumentStatus.COMPLETED
        )

        summary_model = ExtractionSummary(
            pages_inspected=len(extracted_pages),
            pages_with_text=pages_with_text,
            empty_text_pages=empty_text_pages,
            potentially_scanned_pages=potentially_scanned_pages,
            pages_with_tables=table_summary.pages_with_tables,
            pages_without_tables=table_summary.pages_without_tables,
            pages_with_table_errors=table_summary.pages_with_errors,
            total_tables_found=total_tables,
            warnings=warnings,
        )

        doc_record = DocumentRecord(
            id=document_id,
            project_id=project_id,
            owner_user_id=owner_user_id,
            original_filename=safe_name,
            storage_filename=storage_filename,
            document_type=document_type.value,
            file_size_bytes=file_size_bytes,
            mime_type=normalized_mime,
            page_count=len(extracted_pages),
            total_characters=total_chars,
            table_count=total_tables,
            warning_count=len(warnings),
            status=final_status.value,
            extraction_method=doc_extraction_method,
            extraction_summary=summary_model.model_dump(),
            error_message=None,
            uploaded_at=uploaded_at,
            processed_at=processed_at,
        )

        page_records = [
            DocumentPageRecord(
                document_id=document_id,
                page_number=p.page_number,
                extracted_text=p.extracted_text,
                char_count=p.char_count,
                is_empty_text=p.is_empty_text,
                needs_ocr=p.needs_ocr,
                extraction_status=p.extraction_status,
                extraction_method=p.extraction_method,
                extracted_at=processed_at,
                layout_metadata=p.layout_metadata,
                error_message=p.error_message,
            )
            for p in extracted_pages
        ]

        table_records = [
            DocumentTableRecord(
                document_id=document_id,
                page_number=t.page_number,
                table_index=t.table_index,
                row_count=t.row_count,
                column_count=t.column_count,
                table_data={
                    "raw_rows": t.raw_rows,
                    "normalized_rows": t.normalized_rows,
                    "bbox": t.bbox,
                    "extraction_strategy": t.extraction_method,
                },
                extraction_status=t.extraction_status,
                extraction_method=t.extraction_method,
                extracted_at=processed_at,
                error_message=t.error_message,
            )
            for t in table_summary.tables
        ]

        db.add(doc_record)
        db.add_all(page_records)
        db.add_all(table_records)
        db.commit()

        return DocumentUploadResponse(
            id=document_id,
            project_id=project_id,
            owner_user_id=owner_user_id,
            original_filename=safe_name,
            document_type=document_type,
            file_size_bytes=file_size_bytes,
            page_count=len(extracted_pages),
            total_characters=total_chars,
            table_count=total_tables,
            status=final_status,
            extraction_summary=summary_model,
            uploaded_at=uploaded_at,
            processed_at=processed_at,
        )
    except SQLAlchemyError as exc:
        db.rollback()
        delete_stored_file(storage_dir, storage_filename)
        logger.exception("Database error while persisting document_id=%s", document_id)
        raise DatabaseOperationError("Failed to persist document extraction results.") from exc
    except Exception:
        db.rollback()
        delete_stored_file(storage_dir, storage_filename)
        raise


def ingest_and_process_from_path(
    db: Session,
    safe_name: str,
    normalized_mime: str,
    temp_path: Path,
    file_size_bytes: int,
    document_type: DocumentType,
    storage_dir: Path,
    ocr_settings: OcrSettings | None = None,
    ocr_engine: OcrEngine | None = None,
    owner_user_id: str | None = None,
    project_id: str | None = None,
) -> DocumentUploadResponse:
    """Validate PDF structure from a streamed temp file, store privately, extract, and persist."""
    _validate_pdf_file_structure(temp_path, None, safe_name)

    active_ocr = ocr_engine
    min_chars = 20
    if ocr_settings is not None:
        min_chars = ocr_settings.min_text_chars
        if active_ocr is None and ocr_settings.enabled:
            active_ocr = TesseractOcrEngine(ocr_settings)

    document_id = str(uuid.uuid4())
    storage_filename = generate_storage_filename(document_id)
    stored_path = save_upload_from_path(storage_dir, storage_filename, temp_path)

    return _extract_and_persist(
        db=db,
        document_id=document_id,
        storage_filename=storage_filename,
        stored_path=stored_path,
        safe_name=safe_name,
        normalized_mime=normalized_mime,
        file_size_bytes=file_size_bytes,
        document_type=document_type,
        storage_dir=storage_dir,
        ocr_engine=active_ocr,
        ocr_min_text_chars=min_chars,
        owner_user_id=owner_user_id,
        project_id=project_id,
    )


def ingest_and_process_document(
    db: Session,
    filename: str | None,
    content_type: str | None,
    file_bytes: bytes,
    document_type: DocumentType,
    max_size_bytes: int,
    storage_dir: Path,
) -> DocumentUploadResponse:
    """Validate, store, extract text and tables, and persist a DPR PDF from bytes."""
    safe_name = validate_upload_metadata(
        filename=filename,
        content_type=content_type,
        file_bytes=file_bytes,
        max_size_bytes=max_size_bytes,
    )
    _, normalized_mime = validate_filename_and_mime(filename, content_type)
    _validate_pdf_file_structure(None, file_bytes, safe_name)

    document_id = str(uuid.uuid4())
    storage_filename = generate_storage_filename(document_id)
    stored_path = save_upload_bytes(storage_dir, storage_filename, file_bytes)

    return _extract_and_persist(
        db=db,
        document_id=document_id,
        storage_filename=storage_filename,
        stored_path=stored_path,
        safe_name=safe_name,
        normalized_mime=normalized_mime,
        file_size_bytes=len(file_bytes),
        document_type=document_type,
        storage_dir=storage_dir,
    )


def list_documents(
    db: Session,
    page: int,
    page_size: int,
    search: str | None = None,
    document_type: DocumentType | None = None,
    status_filter: DocumentStatus | None = None,
    sort_by: str = "uploaded_at",
    sort_order: str = "desc",
    access_clause=None,
) -> DocumentListResponse:
    """Return a paginated, filtered, and stably sorted list of documents."""
    filters = []
    if access_clause is not None:
        filters.append(access_clause)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(DocumentRecord.original_filename.ilike(pattern))
    if document_type is not None:
        filters.append(DocumentRecord.document_type == document_type.value)
    if status_filter is not None:
        filters.append(DocumentRecord.status == status_filter.value)

    count_stmt = select(func.count(DocumentRecord.id))
    if filters:
        count_stmt = count_stmt.where(*filters)
    total_records = db.execute(count_stmt).scalar_one()

    sort_columns = {
        "uploaded_at": DocumentRecord.uploaded_at,
        "original_filename": DocumentRecord.original_filename,
        "page_count": DocumentRecord.page_count,
        "file_size_bytes": DocumentRecord.file_size_bytes,
    }
    primary_col = sort_columns.get(sort_by, DocumentRecord.uploaded_at)
    order_expr = desc(primary_col) if sort_order == "desc" else asc(primary_col)

    stmt = (
        select(DocumentRecord)
        .where(*filters)
        .order_by(order_expr, asc(DocumentRecord.id))
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    rows = db.execute(stmt).scalars().all()
    total_pages = max(1, math.ceil(total_records / page_size)) if total_records > 0 else 0

    return DocumentListResponse(
        items=[DocumentListItem.model_validate(row) for row in rows],
        total_records=total_records,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def _get_document_or_raise(db: Session, document_id: str) -> DocumentRecord:
    """Validate UUID and fetch a document record or raise DocumentNotFoundError."""
    normalized_id = validate_uuid(document_id)
    doc = db.get(DocumentRecord, normalized_id)
    if doc is None:
        raise DocumentNotFoundError("Document not found.")
    return doc


def get_document_detail(db: Session, document_id: str) -> DocumentDetailResponse:
    """Return document metadata and extraction summary without full page text."""
    doc = _get_document_or_raise(db, document_id)
    return DocumentDetailResponse.model_validate(doc)


def get_document_status(db: Session, document_id: str) -> DocumentStatusResponse:
    """Return processing status and page/table counts for a document."""
    doc = _get_document_or_raise(db, document_id)
    extracted_pages = db.execute(
        select(func.count(DocumentPageRecord.id)).where(
            DocumentPageRecord.document_id == doc.id
        )
    ).scalar_one()

    summary = (
        ExtractionSummary.model_validate(doc.extraction_summary)
        if doc.extraction_summary
        else None
    )
    return DocumentStatusResponse(
        document_id=doc.id,
        status=doc.status,
        extraction_summary=summary,
        page_count=doc.page_count,
        extracted_page_count=extracted_pages,
        table_count=doc.table_count,
        warning_count=doc.warning_count,
        error_message=doc.error_message,
    )


def list_document_pages(
    db: Session,
    document_id: str,
    page: int,
    page_size: int,
    empty_only: bool | None = None,
) -> PageListResponse:
    """Return paginated page metadata for a document."""
    doc = _get_document_or_raise(db, document_id)

    filters = [DocumentPageRecord.document_id == doc.id]
    if empty_only is True:
        filters.append(DocumentPageRecord.is_empty_text.is_(True))
    elif empty_only is False:
        filters.append(DocumentPageRecord.is_empty_text.is_(False))

    total_records = db.execute(
        select(func.count(DocumentPageRecord.id)).where(*filters)
    ).scalar_one()

    rows = (
        db.execute(
            select(DocumentPageRecord)
            .where(*filters)
            .order_by(asc(DocumentPageRecord.page_number))
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )

    total_pages = max(1, math.ceil(total_records / page_size)) if total_records > 0 else 0
    return PageListResponse(
        document_id=doc.id,
        original_filename=doc.original_filename,
        items=[PageSummary.model_validate(r) for r in rows],
        total_records=total_records,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def get_document_page(
    db: Session,
    document_id: str,
    page_number: int,
) -> PageDetailResponse:
    """Return extracted text and metadata for a single page."""
    doc = _get_document_or_raise(db, document_id)
    page_row = db.execute(
        select(DocumentPageRecord).where(
            DocumentPageRecord.document_id == doc.id,
            DocumentPageRecord.page_number == page_number,
        )
    ).scalar_one_or_none()

    if page_row is None:
        raise DocumentNotFoundError(
            f"Page {page_number} not found for this document."
        )

    return PageDetailResponse(
        document_id=doc.id,
        original_filename=doc.original_filename,
        page_number=page_row.page_number,
        extracted_text=page_row.extracted_text,
        char_count=page_row.char_count,
        is_empty_text=page_row.is_empty_text,
        needs_ocr=page_row.needs_ocr,
        extraction_method=page_row.extraction_method,
        extraction_status=page_row.extraction_status,
        extracted_at=page_row.extracted_at,
        error_message=page_row.error_message,
    )


def list_document_tables(
    db: Session,
    document_id: str,
    page_number: int | None = None,
) -> TableListResponse:
    """Return extracted tables for a document, optionally filtered by page."""
    doc = _get_document_or_raise(db, document_id)
    filters = [DocumentTableRecord.document_id == doc.id]
    if page_number is not None:
        filters.append(DocumentTableRecord.page_number == page_number)

    rows = (
        db.execute(
            select(DocumentTableRecord)
            .where(*filters)
            .order_by(
                asc(DocumentTableRecord.page_number),
                asc(DocumentTableRecord.table_index),
            )
        )
        .scalars()
        .all()
    )

    items = [
        TableItem(
            id=r.id,
            document_id=r.document_id,
            page_number=r.page_number,
            table_index=r.table_index,
            row_count=r.row_count,
            column_count=r.column_count,
            table_data=TableDataPayload.model_validate(r.table_data),
            extraction_method=r.extraction_method,
            extraction_status=r.extraction_status,
            extracted_at=r.extracted_at,
            error_message=r.error_message,
        )
        for r in rows
    ]

    return TableListResponse(
        document_id=doc.id,
        original_filename=doc.original_filename,
        page_number=page_number,
        total_tables=len(items),
        items=items,
    )


def delete_document(
    db: Session,
    document_id: str,
    storage_dir: Path,
) -> DocumentDeleteResponse:
    """Delete a document's stored file and cascading database records safely."""
    doc = _get_document_or_raise(db, document_id)
    storage_deleted, storage_err = delete_stored_file(
        storage_dir,
        doc.storage_filename,
    )
    if not storage_deleted:
        raise StorageDeletionError(
            storage_err or "Unable to delete stored document file."
        )

    try:
        db.delete(doc)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database error while deleting document_id=%s", document_id)
        raise DatabaseOperationError("Failed to delete document record.") from exc

    return DocumentDeleteResponse(
        document_id=doc.id,
        deleted=True,
        storage_deleted=True,
        message="Document and extracted records deleted successfully.",
    )
