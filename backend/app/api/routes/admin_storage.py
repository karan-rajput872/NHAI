"""Admin-only storage integrity audit, quarantine, and lifecycle endpoints."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.auth import require_admin
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.models.user import UserRecord
from app.schemas.storage import (
    CleanupDryRunResponse,
    CleanupExecuteRequest,
    CleanupExecuteResponse,
    QuarantineListResponse,
    QuarantinePurgeRequest,
    QuarantinePurgeResponse,
    QuarantineRestoreRequest,
    QuarantineRestoreResponse,
    StorageAuditResponse,
    StorageHealthResponse,
)
from app.services.storage_lifecycle_service import (
    QuarantineConflictError,
    QuarantineItemNotFoundError,
    StorageLifecyclePolicyError,
    dry_run_orphan_cleanup,
    execute_orphan_cleanup,
    get_storage_audit_response,
    get_storage_health,
    list_quarantine_items,
    purge_expired_quarantine_items,
    restore_quarantined_item,
)

router = APIRouter(prefix="/admin/storage", tags=["admin-storage"])


@router.get("/health", response_model=StorageHealthResponse)
def admin_storage_health(
    current_user: UserRecord = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> StorageHealthResponse:
    """Return operational storage health summary (ADMIN only)."""
    _ = current_user
    return get_storage_health(
        db,
        upload_dir=settings.resolved_upload_dir,
        temp_dir=settings.resolved_temp_dir,
        quarantine_dir=settings.resolved_quarantine_dir,
        cleanup_enabled=settings.storage_cleanup_enabled,
        orphan_grace_period_hours=settings.storage_orphan_grace_period_hours,
        quarantine_retention_days=settings.storage_quarantine_retention_days,
        max_items=settings.storage_max_audit_items,
    )


@router.get("/audit", response_model=StorageAuditResponse)
def admin_storage_audit(
    max_items: int | None = Query(default=None, ge=1, le=2000),
    current_user: UserRecord = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> StorageAuditResponse:
    """Run read-only storage integrity scan across DB and disk (ADMIN only)."""
    _ = current_user
    limit = max_items or settings.storage_max_audit_items
    return get_storage_audit_response(
        db,
        upload_dir=settings.resolved_upload_dir,
        temp_dir=settings.resolved_temp_dir,
        quarantine_dir=settings.resolved_quarantine_dir,
        max_items=limit,
    )


@router.post("/cleanup/dry-run", response_model=CleanupDryRunResponse)
def admin_storage_cleanup_dry_run(
    grace_period_hours: int | None = Query(default=None, ge=0, le=8760),
    current_user: UserRecord = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CleanupDryRunResponse:
    """Preview orphan files eligible for quarantine without modifying disk (ADMIN only)."""
    effective_grace = (
        grace_period_hours
        if grace_period_hours is not None
        else settings.storage_orphan_grace_period_hours
    )
    return dry_run_orphan_cleanup(
        db,
        upload_dir=settings.resolved_upload_dir,
        grace_period_hours=effective_grace,
        max_items=settings.storage_max_audit_items,
        actor_user_id=current_user.id,
    )


@router.post("/cleanup/execute", response_model=CleanupExecuteResponse)
def admin_storage_cleanup_execute(
    payload: CleanupExecuteRequest,
    grace_period_hours: int | None = Query(default=None, ge=0, le=8760),
    current_user: UserRecord = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> CleanupExecuteResponse:
    """Move eligible orphan files into quarantine after explicit confirmation (ADMIN only)."""
    effective_grace = (
        grace_period_hours
        if grace_period_hours is not None
        else settings.storage_orphan_grace_period_hours
    )
    try:
        return execute_orphan_cleanup(
            db,
            upload_dir=settings.resolved_upload_dir,
            quarantine_dir=settings.resolved_quarantine_dir,
            grace_period_hours=effective_grace,
            cleanup_enabled=settings.storage_cleanup_enabled,
            confirm=payload.confirm,
            actor_user_id=current_user.id,
            reason=payload.reason,
            max_items=payload.max_items or settings.storage_max_audit_items,
        )
    except StorageLifecyclePolicyError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.get("/quarantine", response_model=QuarantineListResponse)
def admin_list_quarantine(
    state: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: UserRecord = Depends(require_admin),
    db: Session = Depends(get_db),
) -> QuarantineListResponse:
    """List quarantined storage items with optional state filter (ADMIN only)."""
    _ = current_user
    return list_quarantine_items(
        db,
        state=state,
        page=page,
        page_size=page_size,
    )


@router.post("/quarantine/{item_id}/restore", response_model=QuarantineRestoreResponse)
def admin_restore_quarantine_item(
    item_id: str,
    payload: QuarantineRestoreRequest | None = None,
    current_user: UserRecord = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> QuarantineRestoreResponse:
    """Restore a quarantined file back to upload storage without overwriting (ADMIN only)."""
    req = payload or QuarantineRestoreRequest()
    try:
        return restore_quarantined_item(
            db,
            item_id=item_id,
            upload_dir=settings.resolved_upload_dir,
            quarantine_dir=settings.resolved_quarantine_dir,
            actor_user_id=current_user.id,
            reason=req.reason,
            target_filename=req.target_filename,
        )
    except QuarantineItemNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except QuarantineConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc


@router.post("/quarantine/purge", response_model=QuarantinePurgeResponse)
def admin_purge_quarantine(
    payload: QuarantinePurgeRequest,
    current_user: UserRecord = Depends(require_admin),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> QuarantinePurgeResponse:
    """Permanently purge quarantined items past retention period (ADMIN only)."""
    effective_retention = (
        payload.retention_days
        if payload.retention_days is not None
        else settings.storage_quarantine_retention_days
    )
    try:
        return purge_expired_quarantine_items(
            db,
            quarantine_dir=settings.resolved_quarantine_dir,
            retention_days=effective_retention,
            cleanup_enabled=settings.storage_cleanup_enabled,
            confirm=payload.confirm,
            actor_user_id=current_user.id,
            item_ids=payload.item_ids,
        )
    except StorageLifecyclePolicyError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
