"""Pydantic schemas for project grouping and multi-document associations."""

from datetime import datetime
from typing import Any
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.document import DocumentListItem
from app.schemas.validation import ExplicitRequirementInput


class ProjectCreate(BaseModel):
    """Request payload to create a new engineering project."""

    name: str = Field(..., min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    location: str | None = Field(default=None, max_length=200)
    highway_number: str | None = Field(default=None, max_length=64)
    project_metadata: dict[str, Any] | None = None

    @field_validator("name")
    @classmethod
    def _validate_name(cls, v: str) -> str:
        cleaned = " ".join(v.split())
        if not cleaned:
            raise ValueError("Project name must not be blank.")
        return cleaned


class ProjectUpdate(BaseModel):
    """Partial update payload for an existing project."""

    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    location: str | None = Field(default=None, max_length=200)
    highway_number: str | None = Field(default=None, max_length=64)
    project_metadata: dict[str, Any] | None = None

    @field_validator("name")
    @classmethod
    def _validate_optional_name(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = " ".join(v.split())
        if not cleaned:
            raise ValueError("Project name must not be blank.")
        return cleaned


class ProjectResponse(BaseModel):
    """Project metadata with associated document count."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    owner_user_id: str | None = None
    name: str
    description: str | None = None
    location: str | None = None
    highway_number: str | None = None
    project_metadata: dict[str, Any] | None = None
    document_count: int = 0
    created_at: datetime
    updated_at: datetime


class ProjectListResponse(BaseModel):
    """Paginated list of projects."""

    items: list[ProjectResponse]
    total_records: int
    page: int
    page_size: int
    total_pages: int


class ProjectDeleteResponse(BaseModel):
    """Result of safely deleting a project while preserving its documents."""

    project_id: str
    deleted: bool
    unassigned_documents: int
    message: str


class ProjectDocumentsListResponse(BaseModel):
    """Documents belonging to a specific project."""

    project_id: str
    project_name: str
    items: list[DocumentListItem]
    total_records: int


class ProjectMembershipCreate(BaseModel):
    """Grant a user (e.g., REVIEWER) explicit access to a project."""

    user_id: str = Field(..., min_length=1, max_length=36)
    membership_role: str = Field(default="REVIEWER", pattern="^(REVIEWER|CONTRIBUTOR)$")


class ProjectMembershipResponse(BaseModel):
    """Persisted project membership summary."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    user_id: str
    membership_role: str
    created_at: datetime


class ProjectMembershipListResponse(BaseModel):
    """List of explicit project memberships."""

    project_id: str
    items: list[ProjectMembershipResponse]
    total_records: int


class OwnershipTransferRequest(BaseModel):
    """Administrator-only ownership reassignment request."""

    new_owner_user_id: str = Field(..., min_length=1, max_length=36)


class ProjectDocumentAssociationResponse(BaseModel):
    """Result of associating or unassigning a document with a project."""

    project_id: str
    document_id: str
    associated: bool
    message: str


class ProjectValidationRequest(BaseModel):
    """Optional parameters for running project-scoped cross-document validation."""

    primary_document_id: str | None = None
    related_document_ids: list[str] = Field(default_factory=list)
    explicit_requirements: list[ExplicitRequirementInput] = Field(default_factory=list)
