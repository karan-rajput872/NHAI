"""Document upload and PDF text-extraction endpoints."""

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from app.core.config import Settings, get_settings
from app.document_processing.pdf_processor import (
    FileTooLargeError,
    InvalidFileError,
    PDFProcessingError,
    extract_pdf_text,
)
from app.models.document import DocumentProcessResponse

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post(
    "/process",
    response_model=DocumentProcessResponse,
    status_code=status.HTTP_200_OK,
)
async def process_document(
    file: UploadFile = File(...),
    settings: Settings = Depends(get_settings),
) -> DocumentProcessResponse:
    """Validate an uploaded PDF and extract page-level text with page numbers."""
    try:
        file_bytes = await file.read()
        return extract_pdf_text(
            filename=file.filename,
            content_type=file.content_type,
            file_bytes=file_bytes,
            max_size_bytes=settings.max_upload_size_bytes,
            temp_dir=settings.resolved_temp_dir,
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
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    finally:
        await file.close()
