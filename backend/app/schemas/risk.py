"""Pydantic schemas for Phase J engineering intelligence, risk register, analytics, trends, and explanations."""

from datetime import datetime
from enum import Enum
from pydantic import BaseModel, ConfigDict, Field


class RiskStatus(str, Enum):
    """Operational risk lifecycle states (distinct from Phase I review status)."""

    OPEN = "OPEN"
    UNDER_REVIEW = "UNDER_REVIEW"
    MITIGATION_PLANNED = "MITIGATION_PLANNED"
    MITIGATION_IN_PROGRESS = "MITIGATION_IN_PROGRESS"
    MONITORING = "MONITORING"
    RESOLVED = "RESOLVED"
    REOPENED = "REOPENED"
    CLOSED = "CLOSED"


class RiskPriority(str, Enum):
    """Operational attention categories (NOT official engineering safety ratings)."""

    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MODERATE = "MODERATE"
    LOW = "LOW"
    UNASSESSED = "UNASSESSED"


class RiskActionName(str, Enum):
    """Permitted lifecycle transitions on a ProjectRiskRecord."""

    START_REVIEW = "START_REVIEW"
    PLAN_MITIGATION = "PLAN_MITIGATION"
    START_MITIGATION = "START_MITIGATION"
    START_MONITORING = "START_MONITORING"
    RESOLVE = "RESOLVE"
    CLOSE = "CLOSE"
    REOPEN = "REOPEN"


class RiskCreateRequest(BaseModel):
    """Create a project risk explicitly from an existing validation finding."""

    validation_result_id: str = Field(min_length=1, max_length=64)
    assigned_to_user_id: str | None = Field(default=None, max_length=64)
    mitigation_notes: str | None = Field(default=None, max_length=2000)


class RiskUpdateRequest(BaseModel):
    """Update non-lifecycle operational fields (notes/due date) with optimistic concurrency."""

    expected_version: int = Field(ge=1)
    mitigation_notes: str | None = Field(default=None, max_length=2000)
    target_due_date: datetime | None = None


class RiskActionRequest(BaseModel):
    """Execute a controlled risk lifecycle transition."""

    action: RiskActionName
    expected_version: int = Field(ge=1)
    justification: str | None = Field(default=None, max_length=2000)
    mitigation_notes: str | None = Field(default=None, max_length=2000)
    target_due_date: datetime | None = None


class RiskOverrideRequest(BaseModel):
    """Human operational priority override (preserves system_score and validation output)."""

    new_priority: RiskPriority
    expected_version: int = Field(ge=1)
    justification: str = Field(min_length=3, max_length=2000)


class RiskAssignmentRequest(BaseModel):
    """Assign, reassign, or unassign a project risk."""

    assigned_to_user_id: str | None = Field(default=None, max_length=64)
    expected_version: int = Field(ge=1)
    justification: str | None = Field(default=None, max_length=2000)


class ProjectRiskResponse(BaseModel):
    """Summary risk register entry."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    finding_review_id: str | None = None
    validation_result_id: str | None = None
    primary_document_id: str | None = None
    risk_fingerprint: str
    title: str
    description: str
    risk_category: str
    status: str
    system_score: float | None = None
    system_priority: str
    human_priority_override: str | None = None
    effective_priority: str
    risk_model_version: str
    evidence_confidence: float | None = None
    assigned_to_user_id: str | None = None
    created_by_user_id: str | None = None
    target_due_date: datetime | None = None
    mitigation_notes: str | None = None
    version: int
    source_finding_ids: list[str]
    source_document_ids: list[str]
    first_detected_at: datetime
    last_detected_at: datetime
    last_assessed_at: datetime
    resolved_at: datetime | None = None
    closed_at: datetime | None = None


class LinkedReviewSummary(BaseModel):
    """Authoritative Phase I review status linked to a risk."""

    review_id: str
    status: str
    latest_decision: str | None = None
    assigned_to_user_id: str | None = None
    awaiting_action: bool


class ProjectRiskDetailResponse(ProjectRiskResponse):
    """Detailed risk including evidence references and linked Phase I review."""

    source_references: list[dict]
    linked_review: LinkedReviewSummary | None = None


class ProjectRiskListResponse(BaseModel):
    """Paginated project risk register listing."""

    project_id: str
    project_name: str
    items: list[ProjectRiskResponse]
    total_records: int
    page: int
    page_size: int
    total_pages: int


class RiskAssessmentResponse(BaseModel):
    """Immutable historical risk assessment snapshot."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    risk_id: str
    project_id: str
    risk_model_version: str
    risk_score: float | None = None
    risk_level: str
    severity_score: float | None = None
    impact_score: float | None = None
    recurrence_count: int
    confidence_score: float | None = None
    scope_count: int
    review_state_at_assessment: str | None = None
    human_override_at_assessment: str | None = None
    calculation_explanation: dict
    source_finding_ids: list[str]
    source_document_ids: list[str]
    assessed_at: datetime


class RiskActionResponse(BaseModel):
    """Append-only risk audit action entry."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    risk_id: str
    actor_user_id: str | None = None
    action_type: str
    previous_status: str | None = None
    new_status: str
    previous_priority: str | None = None
    new_priority: str | None = None
    previous_assignee_id: str | None = None
    new_assignee_id: str | None = None
    justification: str | None = None
    created_at: datetime


class RiskAssessRunResponse(BaseModel):
    """Summary of a project-level risk assessment / reassessment run."""

    project_id: str
    risk_model_version: str
    total_findings_inspected: int
    risks_created: int
    risks_reassessed: int
    trend_events_recorded: int
    assessed_at: datetime


class RiskAssessmentSummaryResponse(BaseModel):
    """Aggregated project risk register summary."""

    project_id: str
    project_name: str
    risk_model_version: str
    disclaimer: str
    total_risks: int
    counts_by_priority: dict[str, int]
    counts_by_status: dict[str, int]
    counts_by_category: dict[str, int]
    unresolved_high_or_critical: int


class RiskCorrelationGroupResponse(BaseModel):
    """Conservative cross-document risk correlation group."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    correlation_key: str
    match_classification: str
    algorithm_version: str
    confidence: float | None = None
    matching_dimensions: list[str]
    matching_rationale: str
    related_risk_ids: list[str]
    related_finding_ids: list[str]
    source_document_ids: list[str]
    first_observed_at: datetime
    last_observed_at: datetime


class ReviewAnalyticsResponse(BaseModel):
    """SQL-aggregated Phase I review workflow & turnaround analytics."""

    project_id: str
    project_name: str
    window_days: int | None = None
    total_reviews: int
    unassigned_reviews: int
    counts_by_status: dict[str, int]
    counts_by_category: dict[str, int]
    counts_by_rule: dict[str, int]
    counts_by_assignee: dict[str, int]
    time_unit: str = "calendar_hours"
    avg_time_to_first_action_hours: float | None = None
    avg_time_to_resolution_hours: float | None = None
    median_time_to_resolution_hours: float | None = None
    longest_open_review_hours: float | None = None


class ReviewBottleneckItem(BaseModel):
    """Transparent operational bottleneck indicator."""

    bottleneck_type: str
    review_id: str
    rule_id: str
    status: str
    detail: str


class ReviewBottlenecksResponse(BaseModel):
    """Detected review workflow bottlenecks for a project."""

    project_id: str
    total_bottlenecks: int
    items: list[ReviewBottleneckItem]


class RiskTrendEventResponse(BaseModel):
    """Historical risk trend event."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    risk_id: str | None = None
    event_type: str
    risk_model_version: str
    previous_level: str | None = None
    new_level: str | None = None
    previous_score: float | None = None
    new_score: float | None = None
    details: dict | None = None
    recorded_at: datetime


class RiskTrendsResponse(BaseModel):
    """Historical risk trend summary across assessments."""

    project_id: str
    baseline_at: datetime | None = None
    total_events: int
    counts_by_event_type: dict[str, int]
    model_versions_observed: list[str]
    events: list[RiskTrendEventResponse]


class ExecutiveSummaryResponse(BaseModel):
    """Evidence-backed executive intelligence overview (not engineering certification)."""

    project_id: str
    project_name: str
    generated_at: datetime
    risk_model_version: str
    disclaimer: str
    documents_assessed: int
    total_validation_findings: int
    total_risks: int
    risk_counts_by_priority: dict[str, int]
    risk_counts_by_status: dict[str, int]
    high_priority_unresolved_count: int
    review_counts_by_status: dict[str, int]
    unassigned_reviews: int
    correlation_group_count: int
    recent_trend_counts: dict[str, int]
    low_confidence_finding_count: int


class RiskExplanationCreateRequest(BaseModel):
    """Request to generate an explanatory summary for a risk."""

    use_ai_if_available: bool = True


class RiskExplanationReviewRequest(BaseModel):
    """Human approval or rejection of a generated explanation."""

    approved: bool
    approval_note: str | None = Field(default=None, max_length=1000)


class RiskExplanationResponse(BaseModel):
    """Persisted risk explanation with AI provenance and human approval state."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    risk_id: str
    project_id: str
    provider: str
    is_ai_generated: bool
    approval_status: str
    explanation_text: str
    structured_context: dict
    created_by_user_id: str | None = None
    approved_by_user_id: str | None = None
    approval_note: str | None = None
    created_at: datetime
    reviewed_at: datetime | None = None
