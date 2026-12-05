"""Read-only storage inventory and integrity auditing service."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import uuid
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.document import DocumentRecord

_UUID_PDF_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\.pdf$",
    re.IGNORECASE,
)
_TEMP_FILE_PREFIXES = ("dpr_upload_", "dpr_store_")


@dataclass
class StorageAuditItem:
    """Diagnostic record for a single audited DB reference or filesystem entry."""

    classification: str  # HEALTHY | MISSING | ORPHANED | TEMPORARY | INVALID_PATH | SYMLINK_OR_ESCAPE | UNREADABLE
    location_kind: str  # "upload" | "temp" | "database"
    identifier: str  # safe filename or document_id (never raw host path)
    document_id: str | None = None
    project_id: str | None = None
    owner_user_id: str | None = None
    file_size_bytes: int | None = None
    modified_at: datetime | None = None
    age_hours: float | None = None
    eligible_for_quarantine: bool = False
    detail: str = ""


@dataclass
class StorageAuditReport:
    """Structured read-only inventory and integrity summary."""

    audit_id: str
    audited_at: datetime
    storage_root_exists: bool
    temp_root_exists: bool
    total_document_records: int = 0
    total_physical_files: int = 0
    healthy_count: int = 0
    missing_count: int = 0
    orphaned_count: int = 0
    temporary_count: int = 0
    invalid_path_count: int = 0
    symlink_or_escape_count: int = 0
    unreadable_count: int = 0
    total_referenced_bytes: int = 0
    total_orphaned_bytes: int = 0
    total_temporary_bytes: int = 0
    truncated: bool = False
    items: list[StorageAuditItem] = field(default_factory=list)


def is_valid_storage_filename(name: str) -> bool:
    """Return True if name is a safe flat filename without traversal or separators."""
    if not name or "/" in name or "\\" in name or ".." in name:
        return False
    return True


def _is_temp_filename(name: str) -> bool:
    return name.endswith(".tmp") and name.startswith(_TEMP_FILE_PREFIXES)


def _check_entry_containment(entry: Path, base_dir_resolved: Path) -> tuple[bool, str | None]:
    """Check symlink/containment without modifying filesystem."""
    try:
        if entry.is_symlink():
            resolved = entry.resolve()
            if resolved.parent != base_dir_resolved and base_dir_resolved not in resolved.parents:
                return False, "Symbolic link resolves outside managed storage root."
            return False, "Symbolic links are not permitted in managed storage."
        resolved = entry.resolve()
        if resolved.parent != base_dir_resolved and base_dir_resolved not in resolved.parents:
            return False, "Resolved path escapes managed storage root."
    except OSError as exc:
        return False, f"Failed to resolve path safely: {type(exc).__name__}"
    return True, None


def _check_readable_file(path: Path) -> tuple[bool, str | None]:
    """Check that a regular file can be opened for reading without loading it into memory."""
    try:
        with path.open("rb") as fh:
            fh.read(1)
        return True, None
    except OSError as exc:
        return False, f"File is unreadable ({type(exc).__name__})."


def audit_storage_integrity(
    db: Session,
    storage_dir: Path,
    temp_dir: Path | None = None,
    *,
    grace_period_hours: int = 72,
    max_items: int = 500,
    active_filenames: set[str] | None = None,
) -> StorageAuditReport:
    """Perform a read-only reconciliation between DocumentRecord rows and managed storage."""
    now = datetime.now(timezone.utc)
    active = active_filenames or set()
    storage_exists = storage_dir.exists() and storage_dir.is_dir()
    temp_exists = bool(temp_dir is not None and temp_dir.exists() and temp_dir.is_dir())

    report = StorageAuditReport(
        audit_id=str(uuid.uuid4()),
        audited_at=now,
        storage_root_exists=storage_exists,
        temp_root_exists=temp_exists,
    )

    docs = db.execute(select(DocumentRecord)).scalars().all()
    report.total_document_records = len(docs)
    referenced_names: dict[str, DocumentRecord] = {}

    def _append_item(item: StorageAuditItem) -> None:
        if len(report.items) < max_items:
            report.items.append(item)
        else:
            report.truncated = True

    base_resolved = storage_dir.resolve() if storage_exists else storage_dir

    # 1. Reconcile DB -> Filesystem
    for doc in docs:
        fname = doc.storage_filename
        if not is_valid_storage_filename(fname):
            report.invalid_path_count += 1
            _append_item(
                StorageAuditItem(
                    classification="INVALID_PATH",
                    location_kind="database",
                    identifier=fname or doc.id,
                    document_id=doc.id,
                    project_id=doc.project_id,
                    owner_user_id=doc.owner_user_id,
                    detail="Document record contains an unsafe or invalid storage_filename.",
                )
            )
            continue

        referenced_names[fname] = doc
        if not storage_exists:
            report.missing_count += 1
            _append_item(
                StorageAuditItem(
                    classification="MISSING",
                    location_kind="database",
                    identifier=fname,
                    document_id=doc.id,
                    project_id=doc.project_id,
                    owner_user_id=doc.owner_user_id,
                    detail="Managed storage root directory does not exist.",
                )
            )
            continue

        candidate = storage_dir / fname
        if candidate.is_symlink():
            _, err = _check_entry_containment(candidate, base_resolved)
            report.symlink_or_escape_count += 1
            _append_item(
                StorageAuditItem(
                    classification="SYMLINK_OR_ESCAPE",
                    location_kind="upload",
                    identifier=fname,
                    document_id=doc.id,
                    project_id=doc.project_id,
                    owner_user_id=doc.owner_user_id,
                    detail=err or "Symlink detected at referenced storage path.",
                )
            )
            continue

        if not candidate.exists():
            report.missing_count += 1
            _append_item(
                StorageAuditItem(
                    classification="MISSING",
                    location_kind="database",
                    identifier=fname,
                    document_id=doc.id,
                    project_id=doc.project_id,
                    owner_user_id=doc.owner_user_id,
                    detail="Referenced PDF file is missing from managed storage.",
                )
            )
            continue

        if candidate.is_dir():
            report.invalid_path_count += 1
            _append_item(
                StorageAuditItem(
                    classification="INVALID_PATH",
                    location_kind="upload",
                    identifier=fname,
                    document_id=doc.id,
                    project_id=doc.project_id,
                    owner_user_id=doc.owner_user_id,
                    detail="Expected a regular PDF file but found a directory.",
                )
            )
            continue

        ok_cont, cont_err = _check_entry_containment(candidate, base_resolved)
        if not ok_cont:
            report.symlink_or_escape_count += 1
            _append_item(
                StorageAuditItem(
                    classification="SYMLINK_OR_ESCAPE",
                    location_kind="upload",
                    identifier=fname,
                    document_id=doc.id,
                    project_id=doc.project_id,
                    owner_user_id=doc.owner_user_id,
                    detail=cont_err or "Path containment check failed.",
                )
            )
            continue

        readable, read_err = _check_readable_file(candidate)
        if not readable:
            report.unreadable_count += 1
            _append_item(
                StorageAuditItem(
                    classification="UNREADABLE",
                    location_kind="upload",
                    identifier=fname,
                    document_id=doc.id,
                    project_id=doc.project_id,
                    owner_user_id=doc.owner_user_id,
                    detail=read_err or "File cannot be read.",
                )
            )
            continue

        stat = candidate.stat()
        mtime = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)
        report.healthy_count += 1
        report.total_referenced_bytes += stat.st_size
        _append_item(
            StorageAuditItem(
                classification="HEALTHY",
                location_kind="upload",
                identifier=fname,
                document_id=doc.id,
                project_id=doc.project_id,
                owner_user_id=doc.owner_user_id,
                file_size_bytes=stat.st_size,
                modified_at=mtime,
                detail="Referenced file is present, readable, and contained.",
            )
        )

    # 2. Scan Upload Storage Root (bounded iteration, skipping .quarantine)
    if storage_exists:
        with os.scandir(storage_dir) as entries:
            for entry in entries:
                name = entry.name
                if name == ".quarantine":
                    continue
                entry_path = Path(entry.path)
                if name in referenced_names:
                    # Already accounted for in DB -> Filesystem pass
                    if entry.is_file(follow_symlinks=False):
                        report.total_physical_files += 1
                    continue

                if entry.is_symlink():
                    report.symlink_or_escape_count += 1
                    _append_item(
                        StorageAuditItem(
                            classification="SYMLINK_OR_ESCAPE",
                            location_kind="upload",
                            identifier=name,
                            detail="Symbolic link found inside upload storage directory.",
                        )
                    )
                    continue

                if entry.is_dir(follow_symlinks=False):
                    report.invalid_path_count += 1
                    _append_item(
                        StorageAuditItem(
                            classification="INVALID_PATH",
                            location_kind="upload",
                            identifier=name,
                            detail="Unexpected directory inside upload storage directory.",
                        )
                    )
                    continue

                report.total_physical_files += 1
                stat = entry.stat(follow_symlinks=False)
                mtime = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)
                age_hours = max(0.0, (now - mtime).total_seconds() / 3600.0)

                if _is_temp_filename(name):
                    report.temporary_count += 1
                    report.total_temporary_bytes += stat.st_size
                    _append_item(
                        StorageAuditItem(
                            classification="TEMPORARY",
                            location_kind="upload",
                            identifier=name,
                            file_size_bytes=stat.st_size,
                            modified_at=mtime,
                            age_hours=round(age_hours, 2),
                            eligible_for_quarantine=False,
                            detail="Atomic staging temporary file.",
                        )
                    )
                    continue

                is_active = name in active
                eligible = (not is_active) and (age_hours >= float(grace_period_hours))
                report.orphaned_count += 1
                report.total_orphaned_bytes += stat.st_size
                _append_item(
                    StorageAuditItem(
                        classification="ORPHANED",
                        location_kind="upload",
                        identifier=name,
                        file_size_bytes=stat.st_size,
                        modified_at=mtime,
                        age_hours=round(age_hours, 2),
                        eligible_for_quarantine=eligible,
                        detail=(
                            "Orphaned file exceeds grace period and is eligible for quarantine."
                            if eligible
                            else "Recently modified or active file; protected by grace period."
                        ),
                    )
                )

    # 3. Scan Temp Upload Directory (dpr_upload_*.tmp)
    if temp_exists and temp_dir is not None:
        with os.scandir(temp_dir) as entries:
            for entry in entries:
                if not entry.is_file(follow_symlinks=False):
                    continue
                name = entry.name
                stat = entry.stat(follow_symlinks=False)
                mtime = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)
                age_hours = max(0.0, (now - mtime).total_seconds() / 3600.0)
                report.temporary_count += 1
                report.total_temporary_bytes += stat.st_size
                _append_item(
                    StorageAuditItem(
                        classification="TEMPORARY",
                        location_kind="temp",
                        identifier=name,
                        file_size_bytes=stat.st_size,
                        modified_at=mtime,
                        age_hours=round(age_hours, 2),
                        eligible_for_quarantine=False,
                        detail="Streaming upload temporary file.",
                    )
                )

    return report
