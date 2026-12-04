"""Storage lifecycle management: dry-run, grace-period quarantine, restore, and retention purge."""

from dataclasses import asdict
from datetime import datetime, timedelta, timezone
import logging
import math
from pathlib import Path
import uuid
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.document import DocumentRecord
from app.models.storage_audit import StorageCleanupAuditRecord, StorageQuarantineItemRecord
from app.schemas.storage import (
    CleanupActionResultSchema,
    CleanupCandidateSchema,
    CleanupDryRunResponse,
    CleanupExecuteResponse,
    QuarantineItemSchema,
    QuarantineListResponse,
    QuarantinePurgeResponse,
    QuarantineRestoreResponse,
    StorageAuditItemSchema,
    StorageAuditResponse,
    StorageHealthResponse,
)
from app.services.storage_integrity_service import (
    audit_storage_integrity,
    is_valid_storage_filename,
)
from app.services.storage_service import (
    StorageError,
    get_active_storage_files,
    move_to_quarantine,
    purge_quarantined_file,
    resolve_safe_storage_path,
    restore_from_quarantine,
)

logger = logging.getLogger(__name__)


class StorageLifecycleError(RuntimeError):
    """Base error for storage lifecycle operations."""


class StorageLifecyclePolicyError(StorageLifecycleError):
    """Raised when cleanup/purge policy or confirmation requirements are not met."""


class QuarantineItemNotFoundError(LookupError):
    """Raised when a quarantine item does not exist."""


class QuarantineConflictError(StorageLifecycleError):
    """Raised when restoring or purging conflicts with current state or destination file."""


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _record_audit_event(
    db: Session,
    *,
    operation_id: str,
    actor_user_id: str | None,
    action: str,
    target_identifier: str | None,
    original_filename: str | None,
    quarantine_filename: str | None,
    file_size_bytes: int | None,
    status: str,
    reason: str | None,
    error_code: str | None = None,
    audit_metadata: dict | None = None,
) -> None:
    now = datetime.now(timezone.utc)
    db.add(
        StorageCleanupAuditRecord(
            id=str(uuid.uuid4()),
            operation_id=operation_id,
            actor_user_id=actor_user_id,
            action=action,
            target_identifier=target_identifier or operation_id,
            original_filename=original_filename,
            quarantine_filename=quarantine_filename,
            file_size_bytes=file_size_bytes,
            status=status,
            reason=reason,
            error_code=error_code,
            created_at=now,
            completed_at=now,
            audit_metadata=audit_metadata,
        )
    )


def get_storage_audit_response(
    db: Session,
    *,
    upload_dir: Path,
    temp_dir: Path | None,
    quarantine_dir: Path | None,
    max_items: int,
    grace_period_hours: int = 72,
) -> StorageAuditResponse:
    """Run read-only storage integrity audit and return API schema."""
    report = audit_storage_integrity(
        db=db,
        storage_dir=upload_dir,
        temp_dir=temp_dir,
        grace_period_hours=grace_period_hours,
        max_items=max_items,
        active_filenames=get_active_storage_files(),
    )
    quarantine_exists = bool(
        quarantine_dir is not None and quarantine_dir.exists() and quarantine_dir.is_dir()
    )
    return StorageAuditResponse(
        audit_id=report.audit_id,
        audited_at=report.audited_at,
        storage_root_exists=report.storage_root_exists,
        temp_root_exists=report.temp_root_exists,
        quarantine_dir_exists=quarantine_exists,
        total_document_records=report.total_document_records,
        total_physical_files=report.total_physical_files,
        healthy_count=report.healthy_count,
        missing_count=report.missing_count,
        orphaned_count=report.orphaned_count,
        temporary_count=report.temporary_count,
        invalid_path_count=report.invalid_path_count,
        symlink_or_escape_count=report.symlink_or_escape_count,
        unreadable_count=report.unreadable_count,
        total_referenced_bytes=report.total_referenced_bytes,
        total_orphaned_bytes=report.total_orphaned_bytes,
        total_temporary_bytes=report.total_temporary_bytes,
        truncated=report.truncated,
        items=[StorageAuditItemSchema(**asdict(item)) for item in report.items],
    )


def get_storage_health(
    db: Session,
    *,
    upload_dir: Path,
    temp_dir: Path | None,
    quarantine_dir: Path | None,
    cleanup_enabled: bool,
    orphan_grace_period_hours: int,
    quarantine_retention_days: int,
    max_items: int,
) -> StorageHealthResponse:
    """Compute operational storage health summary."""
    report = audit_storage_integrity(
        db=db,
        storage_dir=upload_dir,
        temp_dir=temp_dir,
        grace_period_hours=orphan_grace_period_hours,
        max_items=max_items,
        active_filenames=get_active_storage_files(),
    )

    quarantined_count = int(
        db.scalar(
            select(func.count())
            .select_from(StorageQuarantineItemRecord)
            .where(StorageQuarantineItemRecord.state == "QUARANTINED")
        )
        or 0
    )
    recent_failure_count = int(
        db.scalar(
            select(func.count())
            .select_from(StorageCleanupAuditRecord)
            .where(StorageCleanupAuditRecord.status == "FAILED")
        )
        or 0
    )

    if report.missing_count > 0 or report.unreadable_count > 0 or recent_failure_count > 0:
        health_status = "degraded"
    elif (
        report.orphaned_count > 0
        or report.invalid_path_count > 0
        or report.symlink_or_escape_count > 0
    ):
        health_status = "attention_required"
    else:
        health_status = "healthy"

    quarantine_exists = bool(
        quarantine_dir is not None and quarantine_dir.exists() and quarantine_dir.is_dir()
    )
    return StorageHealthResponse(
        status=health_status,
        generated_at=report.audited_at,
        cleanup_enabled=cleanup_enabled,
        orphan_grace_period_hours=orphan_grace_period_hours,
        quarantine_retention_days=quarantine_retention_days,
        storage_root_exists=report.storage_root_exists,
        quarantine_dir_exists=quarantine_exists,
        total_document_records=report.total_document_records,
        total_physical_files=report.total_physical_files,
        total_referenced_bytes=report.total_referenced_bytes,
        total_orphaned_bytes=report.total_orphaned_bytes,
        orphaned_count=report.orphaned_count,
        missing_count=report.missing_count,
        temporary_count=report.temporary_count,
        invalid_path_count=report.invalid_path_count,
        symlink_or_escape_count=report.symlink_or_escape_count,
        unreadable_count=report.unreadable_count,
        quarantined_item_count=quarantined_count,
        recent_failure_count=recent_failure_count,
    )


def _evaluate_orphan_candidates(
    db: Session,
    *,
    upload_dir: Path,
    grace_period_hours: int,
    max_items: int,
) -> list[CleanupCandidateSchema]:
    """Identify orphan files in upload_dir and evaluate eligibility against safety rules."""
    active_files = get_active_storage_files()
    report = audit_storage_integrity(
        db=db,
        storage_dir=upload_dir,
        temp_dir=None,
        grace_period_hours=grace_period_hours,
        max_items=max_items,
        active_filenames=active_files,
    )
    now = datetime.now(timezone.utc)
    referenced_filenames = set(db.scalars(select(DocumentRecord.storage_filename)).all())

    candidates: list[CleanupCandidateSchema] = []
    for item in report.items:
        if item.classification != "ORPHANED":
            continue
        filename = item.identifier
        mod_at = _ensure_utc(item.modified_at)
        age_hours = (
            item.age_hours
            if item.age_hours is not None
            else (
                max(0.0, (now - mod_at).total_seconds() / 3600.0)
                if mod_at is not None
                else 0.0
            )
        )

        skip_reason: str | None = None
        if filename in active_files:
            skip_reason = "File is currently locked by an active upload/processing operation."
        elif filename in referenced_filenames:
            skip_reason = "File is referenced by a DocumentRecord."
        elif not is_valid_storage_filename(filename):
            skip_reason = "Filename does not match safe flat storage pattern."
        elif age_hours < float(grace_period_hours):
            skip_reason = (
                f"File age ({age_hours:.2f}h) is within grace period ({grace_period_hours}h)."
            )

        candidates.append(
            CleanupCandidateSchema(
                storage_filename=filename,
                file_size_bytes=item.file_size_bytes or 0,
                modified_at=mod_at,
                age_hours=round(age_hours, 2),
                eligible=skip_reason is None,
                skip_reason=skip_reason,
            )
        )
    return candidates


def dry_run_orphan_cleanup(
    db: Session,
    *,
    upload_dir: Path,
    grace_period_hours: int,
    max_items: int = 500,
    actor_user_id: str | None = None,
) -> CleanupDryRunResponse:
    """Preview orphan files that would be quarantined without mutating disk state."""
    operation_id = str(uuid.uuid4())
    candidates = _evaluate_orphan_candidates(
        db,
        upload_dir=upload_dir,
        grace_period_hours=grace_period_hours,
        max_items=max_items,
    )
    eligible = [c for c in candidates if c.eligible]
    skipped_count = len(candidates) - len(eligible)
    reclaimable_bytes = sum(c.file_size_bytes for c in eligible)

    try:
        _record_audit_event(
            db,
            operation_id=operation_id,
            actor_user_id=actor_user_id,
            action="CLEANUP_DRY_RUN",
            target_identifier=None,
            original_filename=None,
            quarantine_filename=None,
            file_size_bytes=reclaimable_bytes,
            status="SUCCEEDED",
            reason=f"Dry-run evaluated {len(candidates)} orphan files ({len(eligible)} eligible).",
            audit_metadata={
                "total_orphans_found": len(candidates),
                "eligible_count": len(eligible),
                "skipped_count": skipped_count,
                "grace_period_hours": grace_period_hours,
            },
        )
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        logger.exception("Failed to persist dry-run audit record.")

    return CleanupDryRunResponse(
        operation_id=operation_id,
        dry_run=True,
        grace_period_hours=grace_period_hours,
        total_orphans_found=len(candidates),
        eligible_count=len(eligible),
        skipped_count=skipped_count,
        reclaimable_bytes=reclaimable_bytes,
        candidates=candidates,
    )


def execute_orphan_cleanup(
    db: Session,
    *,
    upload_dir: Path,
    quarantine_dir: Path,
    grace_period_hours: int,
    cleanup_enabled: bool,
    confirm: bool,
    actor_user_id: str | None,
    reason: str | None = None,
    max_items: int = 500,
) -> CleanupExecuteResponse:
    """Move eligible orphan files into quarantine after revalidating DB and active locks."""
    if not cleanup_enabled:
        raise StorageLifecyclePolicyError(
            "Storage cleanup execution is disabled (STORAGE_CLEANUP_ENABLED=false)."
        )
    if not confirm:
        raise StorageLifecyclePolicyError(
            "Explicit confirmation (confirm=true) is required to execute storage cleanup."
        )

    operation_id = str(uuid.uuid4())
    executed_at = datetime.now(timezone.utc)
    candidates = _evaluate_orphan_candidates(
        db,
        upload_dir=upload_dir,
        grace_period_hours=grace_period_hours,
        max_items=max_items,
    )

    results: list[CleanupActionResultSchema] = []
    quarantined_count = 0
    skipped_count = 0
    failed_count = 0
    quarantined_bytes = 0
    cleanup_reason = reason or "Orphan file exceeded grace period"

    for candidate in candidates:
        if not candidate.eligible:
            skipped_count += 1
            results.append(
                CleanupActionResultSchema(
                    storage_filename=candidate.storage_filename,
                    file_size_bytes=candidate.file_size_bytes,
                    status="SKIPPED",
                    error=candidate.skip_reason,
                )
            )
            continue

        # Re-check DB reference and active lock right before moving
        if candidate.storage_filename in get_active_storage_files():
            skipped_count += 1
            results.append(
                CleanupActionResultSchema(
                    storage_filename=candidate.storage_filename,
                    file_size_bytes=candidate.file_size_bytes,
                    status="SKIPPED",
                    error="File became active before quarantine move.",
                )
            )
            continue

        existing_doc = db.scalar(
            select(DocumentRecord.id).where(
                DocumentRecord.storage_filename == candidate.storage_filename
            )
        )
        if existing_doc is not None:
            skipped_count += 1
            results.append(
                CleanupActionResultSchema(
                    storage_filename=candidate.storage_filename,
                    file_size_bytes=candidate.file_size_bytes,
                    status="SKIPPED",
                    error="File is now referenced by a DocumentRecord.",
                )
            )
            continue

        try:
            q_filename, file_size, orig_mtime = move_to_quarantine(
                storage_dir=upload_dir,
                quarantine_dir=quarantine_dir,
                storage_filename=candidate.storage_filename,
            )
        except StorageError as exc:
            failed_count += 1
            _record_audit_event(
                db,
                operation_id=operation_id,
                actor_user_id=actor_user_id,
                action="ORPHAN_QUARANTINE",
                target_identifier=None,
                original_filename=candidate.storage_filename,
                quarantine_filename=None,
                file_size_bytes=candidate.file_size_bytes,
                status="FAILED",
                reason=cleanup_reason,
                error_code="QUARANTINE_MOVE_FAILED",
                audit_metadata={"error": str(exc)},
            )
            results.append(
                CleanupActionResultSchema(
                    storage_filename=candidate.storage_filename,
                    file_size_bytes=candidate.file_size_bytes,
                    status="FAILED",
                    error=str(exc),
                )
            )
            continue

        q_item_id = str(uuid.uuid4())
        q_item = StorageQuarantineItemRecord(
            id=q_item_id,
            operation_id=operation_id,
            original_filename=candidate.storage_filename,
            original_relative_location="uploads",
            quarantine_filename=q_filename,
            file_size_bytes=file_size,
            original_mtime=datetime.fromtimestamp(orig_mtime, tz=timezone.utc),
            quarantined_at=datetime.now(timezone.utc),
            reason=cleanup_reason,
            related_document_id=None,
            state="QUARANTINED",
            actor_user_id=actor_user_id,
        )
        try:
            db.add(q_item)
            _record_audit_event(
                db,
                operation_id=operation_id,
                actor_user_id=actor_user_id,
                action="ORPHAN_QUARANTINE",
                target_identifier=q_item_id,
                original_filename=candidate.storage_filename,
                quarantine_filename=q_filename,
                file_size_bytes=file_size,
                status="SUCCEEDED",
                reason=cleanup_reason,
            )
            db.commit()
            quarantined_count += 1
            quarantined_bytes += file_size
            results.append(
                CleanupActionResultSchema(
                    storage_filename=candidate.storage_filename,
                    quarantine_item_id=q_item_id,
                    quarantine_filename=q_filename,
                    file_size_bytes=file_size,
                    status="QUARANTINED",
                )
            )
        except SQLAlchemyError as exc:
            db.rollback()
            # Compensate: restore file back to upload_dir so DB & disk stay consistent
            try:
                restore_from_quarantine(
                    quarantine_dir=quarantine_dir,
                    storage_dir=upload_dir,
                    quarantine_filename=q_filename,
                    target_filename=candidate.storage_filename,
                )
            except StorageError:
                logger.exception(
                    "Failed to compensate quarantine move after DB error for %s",
                    candidate.storage_filename,
                )
            failed_count += 1
            results.append(
                CleanupActionResultSchema(
                    storage_filename=candidate.storage_filename,
                    file_size_bytes=candidate.file_size_bytes,
                    status="FAILED",
                    error=f"Database error recording quarantine item: {exc}",
                )
            )

    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()

    return CleanupExecuteResponse(
        operation_id=operation_id,
        executed_at=executed_at,
        grace_period_hours=grace_period_hours,
        quarantined_count=quarantined_count,
        skipped_count=skipped_count,
        failed_count=failed_count,
        quarantined_bytes=quarantined_bytes,
        results=results,
    )


def list_quarantine_items(
    db: Session,
    *,
    state: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> QuarantineListResponse:
    """List quarantine items with optional state filter and pagination."""
    stmt = select(StorageQuarantineItemRecord)
    count_stmt = select(func.count()).select_from(StorageQuarantineItemRecord)
    if state:
        stmt = stmt.where(StorageQuarantineItemRecord.state == state)
        count_stmt = count_stmt.where(StorageQuarantineItemRecord.state == state)

    total = int(db.scalar(count_stmt) or 0)
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    offset = (page - 1) * page_size
    rows = list(
        db.scalars(
            stmt.order_by(StorageQuarantineItemRecord.quarantined_at.desc())
            .offset(offset)
            .limit(page_size)
        ).all()
    )

    return QuarantineListResponse(
        items=[QuarantineItemSchema.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def restore_quarantined_item(
    db: Session,
    *,
    item_id: str,
    upload_dir: Path,
    quarantine_dir: Path,
    actor_user_id: str | None,
    reason: str | None = None,
    target_filename: str | None = None,
) -> QuarantineRestoreResponse:
    """Restore a quarantined file back to upload_dir without overwriting existing files."""
    item = db.get(StorageQuarantineItemRecord, item_id)
    if item is None:
        raise QuarantineItemNotFoundError(f"Quarantine item '{item_id}' not found.")
    if item.state != "QUARANTINED":
        raise QuarantineConflictError(
            f"Quarantine item '{item_id}' cannot be restored from state '{item.state}'."
        )

    restore_name = target_filename or item.original_filename
    try:
        dest_path = resolve_safe_storage_path(upload_dir, restore_name)
    except StorageError as exc:
        raise QuarantineConflictError(str(exc)) from exc

    if dest_path.exists():
        raise QuarantineConflictError(
            f"Cannot restore '{restore_name}': destination file already exists in upload storage."
        )

    operation_id = str(uuid.uuid4())
    try:
        restore_from_quarantine(
            quarantine_dir=quarantine_dir,
            storage_dir=upload_dir,
            quarantine_filename=item.quarantine_filename,
            target_filename=restore_name,
        )
    except StorageError as exc:
        _record_audit_event(
            db,
            operation_id=operation_id,
            actor_user_id=actor_user_id,
            action="QUARANTINE_RESTORE",
            target_identifier=item.id,
            original_filename=restore_name,
            quarantine_filename=item.quarantine_filename,
            file_size_bytes=item.file_size_bytes,
            status="FAILED",
            reason=reason or "Admin quarantine restore",
            error_code="RESTORE_FAILED",
            audit_metadata={"error": str(exc)},
        )
        db.commit()
        raise QuarantineConflictError(str(exc)) from exc

    restored_at = datetime.now(timezone.utc)
    item.state = "RESTORED"
    item.restored_at = restored_at
    _record_audit_event(
        db,
        operation_id=operation_id,
        actor_user_id=actor_user_id,
        action="QUARANTINE_RESTORE",
        target_identifier=item.id,
        original_filename=restore_name,
        quarantine_filename=item.quarantine_filename,
        file_size_bytes=item.file_size_bytes,
        status="SUCCEEDED",
        reason=reason or "Admin quarantine restore",
    )
    db.commit()

    return QuarantineRestoreResponse(
        item_id=item.id,
        original_filename=item.original_filename,
        restored_filename=restore_name,
        state=item.state,
        restored_at=restored_at,
        message="Quarantined file restored successfully.",
    )


def purge_expired_quarantine_items(
    db: Session,
    *,
    quarantine_dir: Path,
    retention_days: int,
    cleanup_enabled: bool,
    confirm: bool,
    actor_user_id: str | None,
    item_ids: list[str] | None = None,
) -> QuarantinePurgeResponse:
    """Permanently purge quarantined items older than retention_days."""
    if not cleanup_enabled:
        raise StorageLifecyclePolicyError(
            "Storage cleanup/purge is disabled (STORAGE_CLEANUP_ENABLED=false)."
        )
    if not confirm:
        raise StorageLifecyclePolicyError(
            "Explicit confirmation (confirm=true) is required to purge quarantine items."
        )

    operation_id = str(uuid.uuid4())
    cutoff = datetime.now(timezone.utc) - timedelta(days=retention_days)

    stmt = select(StorageQuarantineItemRecord).where(
        StorageQuarantineItemRecord.state == "QUARANTINED"
    )
    if item_ids:
        stmt = stmt.where(StorageQuarantineItemRecord.id.in_(item_ids))

    items = list(db.scalars(stmt).all())

    purged_count = 0
    skipped_count = 0
    failed_count = 0
    purged_bytes = 0
    purged_ids: list[str] = []
    errors: list[str] = []

    for item in items:
        q_at = _ensure_utc(item.quarantined_at)
        if q_at is not None and q_at > cutoff:
            skipped_count += 1
            continue

        ok, err = purge_quarantined_file(quarantine_dir, item.quarantine_filename)
        if not ok:
            failed_count += 1
            errors.append(f"{item.id}: {err}")
            _record_audit_event(
                db,
                operation_id=operation_id,
                actor_user_id=actor_user_id,
                action="QUARANTINE_PURGE",
                target_identifier=item.id,
                original_filename=item.original_filename,
                quarantine_filename=item.quarantine_filename,
                file_size_bytes=item.file_size_bytes,
                status="FAILED",
                reason=f"Purge retention_days={retention_days}",
                error_code="PURGE_UNLINK_FAILED",
                audit_metadata={"error": err},
            )
            continue

        item.state = "PURGED"
        item.purged_at = datetime.now(timezone.utc)
        purged_count += 1
        purged_bytes += item.file_size_bytes
        purged_ids.append(item.id)
        _record_audit_event(
            db,
            operation_id=operation_id,
            actor_user_id=actor_user_id,
            action="QUARANTINE_PURGE",
            target_identifier=item.id,
            original_filename=item.original_filename,
            quarantine_filename=item.quarantine_filename,
            file_size_bytes=item.file_size_bytes,
            status="SUCCEEDED",
            reason=f"Purge retention_days={retention_days}",
        )

    db.commit()

    return QuarantinePurgeResponse(
        operation_id=operation_id,
        purged_count=purged_count,
        skipped_count=skipped_count,
        failed_count=failed_count,
        purged_bytes=purged_bytes,
        purged_item_ids=purged_ids,
        errors=errors,
    )
