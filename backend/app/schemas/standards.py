"""Pydantic schemas for the standards register and source verification workflow."""

from datetime import datetime
from enum import Enum
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator


class SourceVerificationStatus(str, Enum):
    """Explicit verification states for registered engineering sources."""

    VERIFIED = "VERIFIED"
    PARTIAL = "PARTIAL"
    SOURCE_UNVERIFIED = "SOURCE_UNVERIFIED"
    DEPRECATED = "DEPRECATED"


class StandardSourceCreate(BaseModel):
    """Request payload to register a standard or project technical requirement."""

    source_code: str = Field(..., min_length=2, max_length=128)
    authority: str = Field(..., min_length=2, max_length=64)
    document_title: str = Field(..., min_length=3, max_length=300)
    document_code: str = Field(..., min_length=2, max_length=128)
    edition: str | None = Field(default=None, max_length=64)
    revision: str | None = Field(default=None, max_length=64)
    publication_year: int | None = Field(default=None, ge=1900, le=2100)
    clause_reference: str | None = Field(default=None, max_length=128)
    page_reference: str | None = Field(default=None, max_length=64)
    requirement_summary: str = Field(..., min_length=3, max_length=4000)
    source_uri: str | None = Field(default=None, max_length=500)
    source_sha256: str | None = Field(default=None, max_length=64)
    applicability_conditions: dict[str, Any] | None = None
    effective_from: datetime | None = None
    effective_until: datetime | None = None

    @field_validator("source_code", "authority", "document_title", "document_code", "requirement_summary")
    @classmethod
    def _strip_required(cls, v: str) -> str:
        cleaned = " ".join(v.split())
        if not cleaned:
            raise ValueError("Field must not be blank.")
        return cleaned


class StandardSourceUpdate(BaseModel):
    """Partial update payload for a registered standard source."""

    authority: str | None = Field(default=None, min_length=2, max_length=64)
    document_title: str | None = Field(default=None, min_length=3, max_length=300)
    document_code: str | None = Field(default=None, min_length=2, max_length=128)
    edition: str | None = Field(default=None, max_length=64)
    revision: str | None = Field(default=None, max_length=64)
    publication_year: int | None = Field(default=None, ge=1900, le=2100)
    clause_reference: str | None = Field(default=None, max_length=128)
    page_reference: str | None = Field(default=None, max_length=64)
    requirement_summary: str | None = Field(default=None, min_length=3, max_length=4000)
    source_uri: str | None = Field(default=None, max_length=500)
    source_sha256: str | None = Field(default=None, max_length=64)
    applicability_conditions: dict[str, Any] | None = None
    effective_from: datetime | None = None
    effective_until: datetime | None = None


class StandardSourceVerifyRequest(BaseModel):
    """Administrative verification request establishing source provenance and notes."""

    verifier_id: str = Field(..., min_length=2, max_length=128)
    verification_notes: str = Field(..., min_length=5, max_length=2000)
    target_status: Literal["VERIFIED", "PARTIAL"] = "VERIFIED"

    @field_validator("verifier_id", "verification_notes")
    @classmethod
    def _strip_verify_fields(cls, v: str) -> str:
        cleaned = " ".join(v.split())
        if not cleaned:
            raise ValueError("Verification fields must not be blank.")
        return cleaned


class StandardSourceDeprecateRequest(BaseModel):
    """Administrative request to deprecate a standard source while preserving history."""

    reason: str = Field(..., min_length=5, max_length=1000)

    @field_validator("reason")
    @classmethod
    def _strip_reason(cls, v: str) -> str:
        cleaned = " ".join(v.split())
        if not cleaned:
            raise ValueError("Deprecation reason must not be blank.")
        return cleaned


class StandardSourceResponse(BaseModel):
    """Serialized standard source record."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    source_code: str
    authority: str
    document_title: str
    document_code: str
    edition: str | None = None
    revision: str | None = None
    publication_year: int | None = None
    clause_reference: str | None = None
    page_reference: str | None = None
    requirement_summary: str
    source_uri: str | None = None
    source_sha256: str | None = None
    verification_status: str
    applicability_conditions: dict[str, Any] | None = None
    effective_from: datetime | None = None
    effective_until: datetime | None = None
    verified_by: str | None = None
    verified_at: datetime | None = None
    verification_notes: str | None = None
    created_at: datetime
    updated_at: datetime


class StandardSourceListResponse(BaseModel):
    """Paginated list of registered standard sources."""

    items: list[StandardSourceResponse]
    total_records: int
    page: int
    page_size: int
    total_pages: int
