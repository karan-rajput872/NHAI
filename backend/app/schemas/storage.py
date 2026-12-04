"""Pydantic schemas for storage integrity auditing, quarantine, and lifecycle endpoints."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class StorageAuditItemSchema(BaseModel):
    """Single item discovered during storage integrity scanning."""

    classification: str
    location_kind: str
    identifier: str
    document_id: str | None = None
    project_id: str | None = None
    owner_user_id: str | None = None
    file_size_bytes: int | None = None
    modified_at: datetime | None = None
    age_hours: float | None = None
    eligible_for_quarantine: bool = False
    detail: str = ""


class StorageAuditResponse(BaseModel):
    """Full storage integrity audit report."""

    audit_id: str
    audited_at: datetime
    storage_root_exists: bool
    temp_root_exists: bool
    quarantine_dir_exists: bool
    total_document_records: int
    total_physical_files: int
    healthy_count: int
    missing_count: int
    orphaned_count: int
    temporary_count: int
    invalid_path_count: int
    symlink_or_escape_count: int
    unreadable_count: int
    total_referenced_bytes: int
    total_orphaned_bytes: int
    total_temporary_bytes: int
    truncated: bool
    items: list[StorageAuditItemSchema]


class StorageHealthResponse(BaseModel):
    """Operational storage health summary for administrators."""

    status: Literal["healthy", "attention_required", "degraded"]
    generated_at: datetime
    cleanup_enabled: bool
    orphan_grace_period_hours: int
    quarantine_retention_days: int
    storage_root_exists: bool
    quarantine_dir_exists: bool
    total_document_records: int
    total_physical_files: int
    total_referenced_bytes: int
    total_orphaned_bytes: int
    orphaned_count: int
    missing_count: int
    temporary_count: int
    invalid_path_count: int
    symlink_or_escape_count: int
    unreadable_count: int
    quarantined_item_count: int
    recent_failure_count: int


class CleanupCandidateSchema(BaseModel):
    """Orphan file candidate evaluated against grace period and safety checks."""

    storage_filename: str
    file_size_bytes: int
    modified_at: datetime | None = None
    age_hours: float
    eligible: bool
    skip_reason: str | None = None


class CleanupDryRunResponse(BaseModel):
    """Dry-run plan of orphan files eligible for quarantine."""

    operation_id: str
    dry_run: bool = True
    grace_period_hours: int
    total_orphans_found: int
    eligible_count: int
    skipped_count: int
    reclaimable_bytes: int
    candidates: list[CleanupCandidateSchema]


class CleanupExecuteRequest(BaseModel):
    """Explicit confirmation payload for executing orphan quarantine."""

    confirm: bool = Field(
        default=False,
        description="Must be explicitly true to move eligible orphan files into quarantine.",
    )
    reason: str | None = Field(default=None, max_length=255)
    max_items: int | None = Field(default=None, ge=1, le=500)


class CleanupActionResultSchema(BaseModel):
    """Outcome for a single file during cleanup execution."""

    storage_filename: str
    quarantine_item_id: str | None = None
    quarantine_filename: str | None = None
    file_size_bytes: int
    status: Literal["QUARANTINED", "SKIPPED", "FAILED"]
    error: str | None = None


class CleanupExecuteResponse(BaseModel):
    """Summary of an executed orphan quarantine run."""

    operation_id: str
    executed_at: datetime
    grace_period_hours: int
    quarantined_count: int
    skipped_count: int
    failed_count: int
    quarantined_bytes: int
    results: list[CleanupActionResultSchema]


class QuarantineItemSchema(BaseModel):
    """Persistent quarantine item metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    operation_id: str
    original_filename: str
    original_relative_location: str
    quarantine_filename: str
    file_size_bytes: int
    original_mtime: datetime | None = None
    quarantined_at: datetime
    reason: str
    related_document_id: str | None = None
    state: str
    restored_at: datetime | None = None
    purged_at: datetime | None = None
    actor_user_id: str | None = None


class QuarantineListResponse(BaseModel):
    """Paginated list of quarantine items."""

    items: list[QuarantineItemSchema]
    total: int
    page: int
    page_size: int
    total_pages: int


class QuarantineRestoreRequest(BaseModel):
    """Optional overrides when restoring a quarantined file."""

    reason: str | None = Field(default=None, max_length=255)
    target_filename: str | None = Field(default=None, max_length=255)


class QuarantineRestoreResponse(BaseModel):
    """Result of restoring a quarantined file back to upload storage."""

    item_id: str
    original_filename: str
    restored_filename: str
    state: str
    restored_at: datetime
    message: str


class QuarantinePurgeRequest(BaseModel):
    """Explicit confirmation payload for purging expired quarantine items."""

    confirm: bool = Field(
        default=False,
        description="Must be explicitly true to permanently delete expired quarantine items.",
    )
    retention_days: int | None = Field(default=None, ge=0, le=3650)
    item_ids: list[str] | None = Field(default=None, max_length=500)


class QuarantinePurgeResponse(BaseModel):
    """Summary of permanent purge of expired quarantine items."""

    operation_id: str
    purged_count: int
    skipped_count: int
    failed_count: int
    purged_bytes: int
    purged_item_ids: list[str]
    errors: list[str]
