"""Pydantic schemas for Phase I engineering review workflow and decision traceability."""

from datetime import datetime
from enum import Enum
from pydantic import BaseModel, ConfigDict, Field


class ReviewStatus(str, Enum):
    """Deterministic lifecycle states for an engineering finding review."""

    OPEN = "OPEN"
    UNDER_REVIEW = "UNDER_REVIEW"
    DECISION_RECORDED = "DECISION_RECORDED"
    DEFERRED = "DEFERRED"
    REQUIRES_CORRECTION = "REQUIRES_CORRECTION"
    RESOLVED = "RESOLVED"
    REOPENED = "REOPENED"


class ReviewActionName(str, Enum):
    """Supported workflow actions/decisions executed through the state machine."""

    START_REVIEW = "START_REVIEW"
    ACCEPT = "ACCEPT"
    REJECT = "REJECT"
    DEFER = "DEFER"
    REQUEST_CORRECTION = "REQUEST_CORRECTION"
    MARK_RESOLVED = "MARK_RESOLVED"
    REOPEN = "REOPEN"


class ReviewDecision(str, Enum):
    """Formal engineering decisions recorded on a finding review."""

    ACCEPT = "ACCEPT"
    REJECT = "REJECT"
    DEFER = "DEFER"
    REQUEST_CORRECTION = "REQUEST_CORRECTION"
    MARK_RESOLVED = "MARK_RESOLVED"


class ReviewCreateRequest(BaseModel):
    """Payload for opening a finding review inside a project."""

    validation_result_id: str = Field(min_length=1, max_length=64)
    assigned_to_user_id: str | None = Field(default=None, max_length=64)
    justification: str | None = Field(default=None, max_length=2000)


class ReviewActionRequest(BaseModel):
    """Payload for executing a state-machine transition or decision."""

    action: ReviewActionName
    expected_version: int = Field(ge=1)
    justification: str | None = Field(default=None, max_length=2000)
    target_due_date: datetime | None = None
    evidence_references: list[dict] | None = None


class ReviewAssignmentRequest(BaseModel):
    """Payload for assigning, reassigning, or unassigning a review."""

    assigned_to_user_id: str | None = Field(default=None, max_length=64)
    expected_version: int = Field(ge=1)
    justification: str | None = Field(default=None, max_length=2000)


class FindingReviewResponse(BaseModel):
    """Summary representation of a persisted finding review."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    primary_document_id: str | None = None
    validation_result_id: str | None = None
    finding_fingerprint: str
    rule_id: str
    rule_version: str
    validation_category: str
    status: str
    latest_decision: str | None = None
    assigned_to_user_id: str | None = None
    created_by_user_id: str | None = None
    version: int
    target_due_date: datetime | None = None
    created_at: datetime
    updated_at: datetime
    resolved_at: datetime | None = None


class FindingReviewDetailResponse(FindingReviewResponse):
    """Detailed finding review including full immutable evidence snapshot."""

    finding_snapshot: dict


class FindingReviewListResponse(BaseModel):
    """Paginated list of finding reviews for a project."""

    project_id: str
    project_name: str
    items: list[FindingReviewResponse]
    total_records: int
    page: int
    page_size: int
    total_pages: int


class ReviewActionResponse(BaseModel):
    """Single immutable audit-history action record."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    review_id: str
    actor_user_id: str | None = None
    action_type: str
    previous_status: str | None = None
    new_status: str
    decision: str | None = None
    justification: str | None = None
    previous_assignee_id: str | None = None
    new_assignee_id: str | None = None
    evidence_references: dict | list | None = None
    created_at: datetime


class ReviewHistoryResponse(BaseModel):
    """Chronological append-only audit trail for a finding review."""

    review_id: str
    project_id: str
    total_actions: int
    actions: list[ReviewActionResponse]


class ProjectReviewSummaryResponse(BaseModel):
    """SQL-aggregated project review dashboard metrics."""

    project_id: str
    project_name: str
    total_reviews: int
    unassigned_reviews: int
    pending_workload: int
    counts_by_status: dict[str, int]
    counts_by_decision: dict[str, int]
    counts_by_category: dict[str, int]
    counts_by_assignee: dict[str, int]
