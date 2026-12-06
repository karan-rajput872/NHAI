"""Document upload, management, page text, and table extraction endpoints."""

from pathlib import Path
import re
from typing import Literal
from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.auth import get_current_active_user, require_engineer_or_admin
from app.core.authorization import (
    build_accessible_document_clause,
    require_document_access,
    require_project_access,
)
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.models.user import UserRecord
from app.document_processing.ocr_engine import OcrSettings, TesseractOcrEngine
from app.document_processing.pdf_processor import (
    FileTooLargeError,
    InvalidFileError,
    PDFProcessingError,
    extract_pdf_text_from_path,
    safe_unlink,
    stream_upload_to_temp_file,
)
from app.schemas.document import (
    DocumentDeleteResponse,
    DocumentDetailResponse,
    DocumentListResponse,
    DocumentProcessResponse,
    DocumentStatus,
    DocumentStatusResponse,
    DocumentType,
    DocumentUploadResponse,
)
from app.schemas.page import PageDetailResponse, PageListResponse
from app.schemas.table import TableListResponse
from app.services.document_service import (
    DatabaseOperationError,
    DocumentNotFoundError,
    InvalidIdentifierError,
    StorageDeletionError,
    delete_document,
    get_document_detail,
    get_document_page,
    get_document_status,
    get_document_storage_metadata,
    ingest_and_process_from_path,
    list_document_pages,
    list_document_tables,
    list_documents,
)
from app.services.object_storage_service import (
    ObjectNotFoundError,
    ObjectStorageError,
    ObjectStorageUnavailableError,
    get_object_storage_adapter,
)
from app.services.storage_service import StorageError, resolve_safe_storage_path

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post(
    "",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    file: UploadFile = File(...),
    document_type: DocumentType = Form(DocumentType.OTHER),
    project_id: str | None = Form(None),
    current_user: UserRecord = Depends(require_engineer_or_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DocumentUploadResponse:
    """Upload a DPR PDF in bounded chunks, offload extraction to threadpool, and persist."""
    temp_path: Path | None = None
    norm_project_id: str | None = None
    if project_id is not None and project_id.strip():
        proj = require_project_access(db, current_user, project_id, write=True)
        norm_project_id = proj.id
    try:
        safe_name, normalized_mime, temp_path, file_size_bytes = (
            await stream_upload_to_temp_file(
                upload_file=file,
                temp_dir=settings.resolved_temp_dir,
                max_size_bytes=settings.max_upload_size_bytes,
            )
        )
        ocr_settings = OcrSettings(
            enabled=settings.ocr_enabled,
            tesseract_cmd=settings.tesseract_cmd,
            languages=settings.ocr_languages,
            dpi=settings.ocr_dpi,
            timeout_seconds=settings.ocr_timeout_seconds,
            min_text_chars=settings.ocr_min_text_chars,
        )
        return await run_in_threadpool(
            ingest_and_process_from_path,
            db=db,
            safe_name=safe_name,
            normalized_mime=normalized_mime,
            temp_path=temp_path,
            file_size_bytes=file_size_bytes,
            document_type=document_type,
            storage_dir=settings.resolved_upload_dir,
            ocr_settings=ocr_settings,
            owner_user_id=current_user.id,
            project_id=norm_project_id,
            object_storage=get_object_storage_adapter(settings),
        )
    except FileTooLargeError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=str(exc),
        ) from exc
    except InvalidFileError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except PDFProcessingError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    except ObjectStorageUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except (StorageError, DatabaseOperationError) as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc
    finally:
        safe_unlink(temp_path)
        await file.close()


@router.post(
    "/process",
    response_model=DocumentProcessResponse,
    status_code=status.HTTP_200_OK,
)
async def process_document(
    file: UploadFile = File(...),
    _user: UserRecord = Depends(require_engineer_or_admin),
    settings: Settings = Depends(get_settings),
) -> DocumentProcessResponse:
    """Stage 1 backward-compatible endpoint: bounded upload + threadpool page text extraction."""
    temp_path: Path | None = None
    try:
        safe_name, _, temp_path, file_size_bytes = (
            await stream_upload_to_temp_file(
                upload_file=file,
                temp_dir=settings.resolved_temp_dir,
                max_size_bytes=settings.max_upload_size_bytes,
            )
        )
        ocr_engine = (
            TesseractOcrEngine(
                OcrSettings(
                    enabled=settings.ocr_enabled,
                    tesseract_cmd=settings.tesseract_cmd,
                    languages=settings.ocr_languages,
                    dpi=settings.ocr_dpi,
                    timeout_seconds=settings.ocr_timeout_seconds,
                    min_text_chars=settings.ocr_min_text_chars,
                )
            )
            if settings.ocr_enabled
            else None
        )
        return await run_in_threadpool(
            extract_pdf_text_from_path,
            temp_path,
            safe_name,
            file_size_bytes,
            ocr_engine,
            settings.ocr_min_text_chars,
        )
    except FileTooLargeError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=str(exc),
        ) from exc
    except InvalidFileError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except PDFProcessingError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    finally:
        safe_unlink(temp_path)
        await file.close()


@router.get("", response_model=DocumentListResponse)
def get_documents(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    search: str | None = Query(None, max_length=200),
    document_type: DocumentType | None = Query(None),
    status_filter: DocumentStatus | None = Query(None, alias="status"),
    sort_by: Literal[
        "uploaded_at",
        "original_filename",
        "page_count",
        "file_size_bytes",
    ] = Query("uploaded_at"),
    sort_order: Literal["asc", "desc"] = Query("desc"),
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> DocumentListResponse:
    """List persisted DPR documents accessible to the authenticated user."""
    access_clause = build_accessible_document_clause(db, current_user)
    return list_documents(
        db=db,
        page=page,
        page_size=page_size,
        search=search,
        document_type=document_type,
        status_filter=status_filter,
        sort_by=sort_by,
        sort_order=sort_order,
        access_clause=access_clause,
    )


@router.get("/{document_id}", response_model=DocumentDetailResponse)
def get_document(
    document_id: str,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> DocumentDetailResponse:
    """Retrieve metadata and extraction summary for a single document."""
    doc = require_document_access(db, current_user, document_id, write=False)
    return get_document_detail(db=db, document_id=doc.id)


@router.get("/{document_id}/status", response_model=DocumentStatusResponse)
def get_status(
    document_id: str,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> DocumentStatusResponse:
    """Retrieve processing status and summary counts for a document."""
    doc = require_document_access(db, current_user, document_id, write=False)
    return get_document_status(db=db, document_id=doc.id)


@router.get("/{document_id}/pages", response_model=PageListResponse)
def get_pages(
    document_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    empty_only: bool | None = Query(None),
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> PageListResponse:
    """List page summaries for a document."""
    doc = require_document_access(db, current_user, document_id, write=False)
    return list_document_pages(
        db=db,
        document_id=doc.id,
        page=page,
        page_size=page_size,
        empty_only=empty_only,
    )


@router.get("/{document_id}/pages/{page_number}", response_model=PageDetailResponse)
def get_page_text(
    document_id: str,
    page_number: int,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> PageDetailResponse:
    """Retrieve extracted text for a specific 1-based page number."""
    if page_number < 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Page number must be 1 or greater.",
        )
    doc = require_document_access(db, current_user, document_id, write=False)
    try:
        return get_document_page(
            db=db,
            document_id=doc.id,
            page_number=page_number,
        )
    except DocumentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.get("/{document_id}/tables", response_model=TableListResponse)
def get_tables(
    document_id: str,
    page_number: int | None = Query(None, ge=1),
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
) -> TableListResponse:
    """Retrieve extracted tables for a document, optionally filtered by page."""
    doc = require_document_access(db, current_user, document_id, write=False)
    return list_document_tables(
        db=db,
        document_id=doc.id,
        page_number=page_number,
    )


@router.get("/{document_id}/download")
def download_document(
    document_id: str,
    mode: Literal["stream", "signed_url"] = Query("stream"),
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """Download an authorized DPR PDF from private object storage or local storage."""
    doc = require_document_access(db, current_user, document_id, write=False)
    safe_disp = re.sub(r"[^A-Za-z0-9._ -]+", "_", doc.original_filename).strip() or "document.pdf"
    storage_meta = get_document_storage_metadata(doc)

    if storage_meta and storage_meta.get("provider") == "supabase_s3":
        object_key = str(storage_meta.get("object_key") or "").strip()
        if not object_key:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stored document object key is missing.")
        adapter = get_object_storage_adapter(settings)
        if adapter is None:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Supabase S3 storage backend is not configured.",
            )
        try:
            if mode == "signed_url":
                url = adapter.generate_signed_download_url(object_key, download_filename=safe_disp)
                return JSONResponse(
                    content={
                        "document_id": doc.id,
                        "download_url": url,
                        "expires_in": settings.supabase_s3_signed_url_expire_seconds,
                    }
                )
            stream = adapter.stream_object(object_key)
        except ObjectNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except ObjectStorageUnavailableError as exc:
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
        except ObjectStorageError as exc:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)) from exc

        return StreamingResponse(
            stream,
            media_type=doc.mime_type or "application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{safe_disp}"'},
        )

    if mode == "signed_url":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Signed download URLs are only available for object-storage documents.",
        )
    try:
        local_path = resolve_safe_storage_path(settings.resolved_upload_dir, doc.storage_filename)
    except StorageError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if not local_path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Stored document file not found.")
    return FileResponse(
        path=local_path,
        media_type=doc.mime_type or "application/pdf",
        filename=safe_disp,
    )


@router.delete("/{document_id}", response_model=DocumentDeleteResponse)
def remove_document(
    document_id: str,
    current_user: UserRecord = Depends(get_current_active_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DocumentDeleteResponse:
    """Delete a document's stored file and cascading database records."""
    doc = require_document_access(db, current_user, document_id, write=True)
    try:
        return delete_document(
            db=db,
            document_id=doc.id,
            storage_dir=settings.resolved_upload_dir,
            quarantine_dir=settings.resolved_quarantine_dir,
            object_storage=get_object_storage_adapter(settings),
        )
    except InvalidIdentifierError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except DocumentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except ObjectStorageUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except (StorageDeletionError, DatabaseOperationError) as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc
