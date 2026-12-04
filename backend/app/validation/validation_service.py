"""Stage 4 validation execution, persistence, and query service."""

from collections import Counter
from datetime import datetime, timezone
import logging
import math
from sqlalchemy import and_, asc, delete, func, or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.document import DocumentRecord
from app.models.extracted_entity import ExtractedEntityRecord
from app.models.project import ProjectRecord
from app.models.standard_source import StandardSourceRecord
from app.models.validation_result import ValidationResultRecord
from app.schemas.validation import (
    ProjectReviewRequiredResponse,
    ProjectValidationListResponse,
    ProjectValidationSummaryResponse,
    RuleCatalogueResponse,
    RuleMetadataResponse,
    ValidationCategory,
    ValidationListResponse,
    ValidationResultResponse,
    ValidationRunRequest,
    ValidationRunResponse,
    ValidationStatus,
    ValidationSummaryResponse,
)
from app.services.document_service import (
    DatabaseOperationError,
    DocumentNotFoundError,
    validate_uuid,
)
from app.services.project_service import ProjectAssociationError, ProjectNotFoundError
from app.services.review_service import relink_reviews_after_revalidation
from app.validation.base import ValidationContext
from app.validation.boq_rules import (
    BOQArithmeticRule,
    BOQConsistencyRule,
    BOQDuplicateItemConsistencyRule,
)
from app.validation.chainage_rules import (
    ChainageProjectLengthConsistencyRule,
    ChainageRangeConsistencyRule,
    StructureChainageConsistencyRule,
)
from app.validation.cost_rules import (
    BOQCostEstimateReconciliationRule,
    CostEstimateConsistencyRule,
)
from app.validation.drainage_rules import DrainageInventoryConsistencyRule
from app.validation.geometry_rules import (
    CrossSectionWidthCompositionRule,
    RoadGeometryConsistencyRule,
)
from app.validation.pavement_rules import (
    PavementThicknessConsistencyRule,
    PavementTotalThicknessArithmeticRule,
)
from app.validation.registry import RuleRegistry
from app.validation.requirement_rules import ExplicitEngineeringRequirementRule
from app.validation.structure_rules import (
    StructureDimensionConsistencyRule,
    StructureMatchReconciliationRule,
)

logger = logging.getLogger(__name__)


def build_default_registry() -> RuleRegistry:
    """Create the default Stage 4 + Phase H rule registry."""
    return RuleRegistry(
        [
            ChainageRangeConsistencyRule(),
            StructureChainageConsistencyRule(),
            ChainageProjectLengthConsistencyRule(),
            RoadGeometryConsistencyRule(),
            CrossSectionWidthCompositionRule(),
            PavementThicknessConsistencyRule(),
            PavementTotalThicknessArithmeticRule(),
            StructureDimensionConsistencyRule(),
            StructureMatchReconciliationRule(),
            DrainageInventoryConsistencyRule(),
            BOQConsistencyRule(),
            BOQArithmeticRule(),
            BOQDuplicateItemConsistencyRule(),
            CostEstimateConsistencyRule(),
            BOQCostEstimateReconciliationRule(),
            ExplicitEngineeringRequirementRule(),
        ]
    )


def _get_document_or_raise(db: Session, document_id: str) -> DocumentRecord:
    normalized_id = validate_uuid(document_id)
    doc = db.get(DocumentRecord, normalized_id)
    if doc is None:
        raise DocumentNotFoundError("Document not found.")
    return doc


def run_document_validation(
    db: Session,
    document_id: str,
    request: ValidationRunRequest | None = None,
    registry: RuleRegistry | None = None,
) -> ValidationRunResponse:
    """Execute Stage 4 validation rules and persist results transactionally."""
    doc = _get_document_or_raise(db, document_id)
    req = request or ValidationRunRequest()

    active_project_id: str | None = None
    if req.project_id is not None:
        norm_proj_id = validate_uuid(req.project_id)
        proj = db.get(ProjectRecord, norm_proj_id)
        if proj is None:
            raise ProjectNotFoundError("Project not found.")
        if doc.project_id != proj.id:
            raise ProjectAssociationError(
                "Primary document does not belong to the specified project."
            )
        active_project_id = proj.id
    elif not req.related_document_ids and doc.project_id is not None:
        active_project_id = doc.project_id

    compared_ids: list[str] = [doc.id]
    if req.related_document_ids:
        for rel_id in req.related_document_ids:
            rel_doc = _get_document_or_raise(db, rel_id)
            if active_project_id is not None and rel_doc.project_id != active_project_id:
                raise ProjectAssociationError(
                    f"Related document '{rel_doc.id}' does not belong to project '{active_project_id}'."
                )
            if rel_doc.id not in compared_ids:
                compared_ids.append(rel_doc.id)
    elif active_project_id is not None:
        project_docs = (
            db.execute(
                select(DocumentRecord)
                .where(DocumentRecord.project_id == active_project_id)
                .order_by(asc(DocumentRecord.uploaded_at), asc(DocumentRecord.id))
            )
            .scalars()
            .all()
        )
        for pdoc in project_docs:
            if pdoc.id not in compared_ids:
                compared_ids.append(pdoc.id)

    entities = (
        db.execute(
            select(ExtractedEntityRecord)
            .where(ExtractedEntityRecord.document_id.in_(compared_ids))
            .order_by(
                asc(ExtractedEntityRecord.document_id),
                asc(ExtractedEntityRecord.page_number),
                asc(ExtractedEntityRecord.entity_type),
                asc(ExtractedEntityRecord.id),
            )
        )
        .scalars()
        .all()
    )

    all_sources = db.execute(select(StandardSourceRecord)).scalars().all()
    sources_map: dict[str, StandardSourceRecord] = {}
    for src in all_sources:
        sources_map[src.id] = src
        sources_map[src.source_code] = src

    active_registry = registry or build_default_registry()
    context = ValidationContext(
        primary_document_id=doc.id,
        compared_document_ids=compared_ids,
        explicit_requirements=req.explicit_requirements,
        project_id=active_project_id,
        document_type=doc.document_type,
        registered_sources=sources_map,
        min_entity_confidence=get_settings().validation_min_entity_confidence,
    )

    findings = active_registry.run_all(entities, context)
    now = datetime.now(timezone.utc)

    records = [
        ValidationResultRecord(
            document_id=doc.id,
            project_id=active_project_id,
            rule_id=f.rule_id,
            rule_name=f.rule_name,
            validation_category=f.validation_category,
            validation_status=f.validation_status,
            summary=f.summary,
            explanation=f.explanation,
            expected_value=f.expected_value,
            observed_value=f.observed_value,
            difference=f.difference,
            tolerance=f.tolerance,
            source_entity_ids=f.source_entity_ids,
            source_references=f.source_references,
            rule_version=f.rule_version,
            evaluated_at=now,
            attributes=f.attributes,
        )
        for f in findings
    ]

    try:
        # Transaction-safe replacement: rollback preserves previous run on DB failure.
        db.execute(
            delete(ValidationResultRecord).where(
                ValidationResultRecord.document_id == doc.id
            )
        )
        if records:
            db.add_all(records)
            db.flush()
            relink_reviews_after_revalidation(
                db,
                project_id=active_project_id,
                new_records=records,
            )
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database error persisting validation results for document_id=%s", doc.id)
        raise DatabaseOperationError("Failed to persist validation results.") from exc

    counts_by_status = dict(Counter(f.validation_status for f in findings))
    counts_by_category = dict(Counter(f.validation_category for f in findings))

    return ValidationRunResponse(
        document_id=doc.id,
        original_filename=doc.original_filename,
        compared_document_ids=compared_ids,
        total_rules_executed=len(active_registry.rules),
        total_results_generated=len(findings),
        counts_by_status=counts_by_status,
        counts_by_category=counts_by_category,
        evaluated_at=now,
    )


def list_validation_results(
    db: Session,
    document_id: str,
    page: int,
    page_size: int,
    validation_category: ValidationCategory | None = None,
    validation_status: ValidationStatus | None = None,
    rule_id: str | None = None,
) -> ValidationListResponse:
    """Return paginated, filtered validation results for a document."""
    doc = _get_document_or_raise(db, document_id)

    filters = [ValidationResultRecord.document_id == doc.id]
    if validation_category is not None:
        filters.append(ValidationResultRecord.validation_category == validation_category.value)
    if validation_status is not None:
        filters.append(ValidationResultRecord.validation_status == validation_status.value)
    if rule_id and rule_id.strip():
        filters.append(ValidationResultRecord.rule_id == rule_id.strip())

    total_records = db.execute(
        select(func.count(ValidationResultRecord.id)).where(*filters)
    ).scalar_one()

    rows = (
        db.execute(
            select(ValidationResultRecord)
            .where(*filters)
            .order_by(
                asc(ValidationResultRecord.validation_category),
                asc(ValidationResultRecord.rule_id),
                asc(ValidationResultRecord.id),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )

    total_pages = max(1, math.ceil(total_records / page_size)) if total_records > 0 else 0
    return ValidationListResponse(
        document_id=doc.id,
        original_filename=doc.original_filename,
        items=[ValidationResultResponse.model_validate(r) for r in rows],
        total_records=total_records,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def get_validation_summary(
    db: Session,
    document_id: str,
) -> ValidationSummaryResponse:
    """Return aggregated counts by status and category for a document."""
    doc = _get_document_or_raise(db, document_id)
    rows = db.execute(
        select(
            ValidationResultRecord.validation_status,
            ValidationResultRecord.validation_category,
            ValidationResultRecord.evaluated_at,
        ).where(ValidationResultRecord.document_id == doc.id)
    ).all()

    return ValidationSummaryResponse(
        document_id=doc.id,
        original_filename=doc.original_filename,
        total_results=len(rows),
        counts_by_status=dict(Counter(r[0] for r in rows)),
        counts_by_category=dict(Counter(r[1] for r in rows)),
        last_evaluated_at=max((r[2] for r in rows), default=None),
    )


def get_validation_result(
    db: Session,
    document_id: str,
    validation_id: str,
) -> ValidationResultResponse:
    """Return a single validation result verifying document ownership."""
    doc = _get_document_or_raise(db, document_id)
    normalized_val_id = validate_uuid(validation_id)

    row = db.execute(
        select(ValidationResultRecord).where(
            ValidationResultRecord.id == normalized_val_id,
            ValidationResultRecord.document_id == doc.id,
        )
    ).scalar_one_or_none()
    if row is None:
        raise DocumentNotFoundError("Validation result not found for this document.")

    return ValidationResultResponse.model_validate(row)


def get_rule_catalogue(registry: RuleRegistry | None = None) -> RuleCatalogueResponse:
    """Return metadata for all registered validation rules."""
    active_registry = registry or build_default_registry()
    items = [
        RuleMetadataResponse(
            rule_id=rule.rule_id,
            rule_name=rule.rule_name,
            rule_version=rule.rule_version,
            domain=rule.domain,
            category=rule.category,
            rule_kind=rule.rule_kind,
            description=rule.description,
            tolerance=rule.tolerance,
            applicable_entity_types=list(rule.applicable_entity_types),
            required_fields=list(rule.required_fields),
            applicable_document_types=list(rule.applicable_document_types),
            required_source_ids=list(rule.required_source_ids),
            is_active=bool(getattr(rule, "is_active", True)),
        )
        for rule in active_registry.rules
    ]
    return RuleCatalogueResponse(total_rules=len(items), rules=items)


def _project_results_filter(project_id: str, doc_ids: list[str]):
    """Scope project queries to explicit project_id or unassigned project docs only."""
    if doc_ids:
        return or_(
            ValidationResultRecord.project_id == project_id,
            and_(
                ValidationResultRecord.project_id.is_(None),
                ValidationResultRecord.document_id.in_(doc_ids),
            ),
        )
    return ValidationResultRecord.project_id == project_id


def get_project_validation_summary(
    db: Session,
    project_id: str,
) -> ProjectValidationSummaryResponse:
    """Return aggregated validation status and category counts across all project documents."""
    norm_proj_id = validate_uuid(project_id)
    proj = db.get(ProjectRecord, norm_proj_id)
    if proj is None:
        raise ProjectNotFoundError("Project not found.")

    doc_ids = list(
        db.scalars(
            select(DocumentRecord.id).where(DocumentRecord.project_id == proj.id)
        ).all()
    )
    rows = db.execute(
        select(
            ValidationResultRecord.document_id,
            ValidationResultRecord.validation_status,
            ValidationResultRecord.validation_category,
            ValidationResultRecord.evaluated_at,
        ).where(_project_results_filter(proj.id, doc_ids))
    ).all()

    return ProjectValidationSummaryResponse(
        project_id=proj.id,
        project_name=proj.name,
        total_documents=len(doc_ids),
        validated_documents=len({r[0] for r in rows}),
        total_results=len(rows),
        counts_by_status=dict(Counter(r[1] for r in rows)),
        counts_by_category=dict(Counter(r[2] for r in rows)),
        last_evaluated_at=max((r[3] for r in rows), default=None),
    )


def list_project_validation_results(
    db: Session,
    project_id: str,
    *,
    page: int = 1,
    page_size: int = 25,
    validation_category: ValidationCategory | None = None,
    validation_status: ValidationStatus | None = None,
    rule_id: str | None = None,
) -> ProjectValidationListResponse:
    """List validation results scoped to an authorized project."""
    norm_proj_id = validate_uuid(project_id)
    proj = db.get(ProjectRecord, norm_proj_id)
    if proj is None:
        raise ProjectNotFoundError("Project not found.")

    doc_ids = list(
        db.scalars(
            select(DocumentRecord.id).where(DocumentRecord.project_id == proj.id)
        ).all()
    )
    filters = [_project_results_filter(proj.id, doc_ids)]
    if validation_category is not None:
        filters.append(ValidationResultRecord.validation_category == validation_category.value)
    if validation_status is not None:
        filters.append(ValidationResultRecord.validation_status == validation_status.value)
    if rule_id and rule_id.strip():
        filters.append(ValidationResultRecord.rule_id == rule_id.strip())

    total_records = int(
        db.scalar(select(func.count(ValidationResultRecord.id)).where(*filters)) or 0
    )
    rows = list(
        db.scalars(
            select(ValidationResultRecord)
            .where(*filters)
            .order_by(
                asc(ValidationResultRecord.validation_category),
                asc(ValidationResultRecord.rule_id),
                asc(ValidationResultRecord.id),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    total_pages = max(1, math.ceil(total_records / page_size)) if total_records > 0 else 0
    return ProjectValidationListResponse(
        project_id=proj.id,
        project_name=proj.name,
        items=[ValidationResultResponse.model_validate(r) for r in rows],
        total_records=total_records,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


def list_project_review_required_findings(
    db: Session,
    project_id: str,
    *,
    page: int = 1,
    page_size: int = 25,
) -> ProjectReviewRequiredResponse:
    """List REVIEW_REQUIRED validation findings across all documents in a project."""
    norm_proj_id = validate_uuid(project_id)
    proj = db.get(ProjectRecord, norm_proj_id)
    if proj is None:
        raise ProjectNotFoundError("Project not found.")

    doc_ids = list(
        db.scalars(
            select(DocumentRecord.id).where(DocumentRecord.project_id == proj.id)
        ).all()
    )
    filters = [
        _project_results_filter(proj.id, doc_ids),
        ValidationResultRecord.validation_status == ValidationStatus.REVIEW_REQUIRED.value,
    ]
    total_records = int(
        db.scalar(select(func.count(ValidationResultRecord.id)).where(*filters)) or 0
    )
    rows = list(
        db.scalars(
            select(ValidationResultRecord)
            .where(*filters)
            .order_by(
                asc(ValidationResultRecord.validation_category),
                asc(ValidationResultRecord.rule_id),
                asc(ValidationResultRecord.id),
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    total_pages = max(1, math.ceil(total_records / page_size)) if total_records > 0 else 0
    return ProjectReviewRequiredResponse(
        project_id=proj.id,
        project_name=proj.name,
        items=[ValidationResultResponse.model_validate(r) for r in rows],
        total_records=total_records,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )
