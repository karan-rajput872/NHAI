"""Phase J tests for provisional risk scoring, risk register lifecycle, overrides, concurrency, and immutability."""

from pathlib import Path
import uuid
import pytest
from sqlalchemy.orm import Session

from app.core.database import Base, create_db_engine
from app.models.document import DocumentRecord
from app.models.finding_review import FindingReviewRecord
from app.schemas.review import ReviewCreateRequest
from app.services.review_service import create_finding_review
from app.models.project import ProjectRecord
from app.models.risk_intelligence import (
    ProjectRiskRecord,
    RiskActionRecord,
    RiskAssessmentRecord,
    RiskTrendEventRecord,
)
from app.models.user import UserRecord
from app.models.validation_result import ValidationResultRecord
from app.schemas.risk import (
    RiskActionName,
    RiskActionRequest,
    RiskAssignmentRequest,
    RiskOverrideRequest,
    RiskPriority,
    RiskUpdateRequest,
)
from app.services.risk_register_service import (
    RiskConflictError,
    assess_project_risks,
    assign_risk,
    execute_risk_action,
    get_risk_assessments,
    get_risk_history,
    override_risk_priority,
    update_risk_metadata,
)
from app.services.risk_scoring_service import RISK_MODEL_VERSION, score_finding_for_risk


def _setup_db(tmp_path: Path) -> Session:
    db_path = tmp_path / "phase_j_scoring.db"
    engine = create_db_engine(f"sqlite:///{db_path.as_posix()}")
    Base.metadata.create_all(bind=engine)
    return Session(engine)


def _seed_project_and_findings(db: Session) -> tuple[UserRecord, ProjectRecord, DocumentRecord, list[ValidationResultRecord]]:
    user = UserRecord(
        id=str(uuid.uuid4()),
        email="eng@nhai.gov.in",
        hashed_password="hash",
        full_name="Lead Engineer",
        role="ADMIN",
        is_active=True,
    )
    project = ProjectRecord(
        id=str(uuid.uuid4()),
        name="NH-44 Widening",
        highway_number="NH-44",
        owner_user_id=user.id,
        project_metadata={},
    )
    doc = DocumentRecord(
        id=str(uuid.uuid4()),
        project_id=project.id,
        owner_user_id=user.id,
        original_filename="dpr_vol1.pdf",
        storage_filename="dpr_vol1.pdf",
        document_type="report",
        file_size_bytes=1024,
        mime_type="application/pdf",
        status="completed",
    )
    f_high = ValidationResultRecord(
        id=str(uuid.uuid4()),
        document_id=doc.id,
        project_id=project.id,
        rule_id="RULE_CROSS_DOC_MISMATCH",
        rule_name="Cross-Document Structure Mismatch",
        rule_version="1.0",
        validation_category="structure",
        validation_status="FAIL",
        summary="Bridge BR-12 span mismatch across drawings and BOQ.",
        explanation="Bridge BR-12 span is 45m in drawing vs 60m in BOQ.",
        source_references=[{"document_id": doc.id, "section": "Section 4.1", "snippet": "BR-12 span 45m vs 60m", "confidence": 0.92}],
        attributes={"confidence_assessment": {"min_confidence": 0.92}},
    )
    f_unassessed = ValidationResultRecord(
        id=str(uuid.uuid4()),
        document_id=doc.id,
        project_id=project.id,
        rule_id="RULE_NOT_EVALUATED",
        rule_name="Drainage Invert Check",
        rule_version="1.0",
        validation_category="drainage",
        validation_status="NOT_EVALUATED",
        summary="Drainage invert level unclear due to poor scan.",
        explanation="Insufficient extracted evidence to evaluate invert level.",
        source_references=[{"document_id": doc.id, "section": "Section 7.2", "snippet": "Invert level unreadable"}],
        attributes={},
    )
    db.add(user)
    db.flush()
    db.add(project)
    db.flush()
    db.add(doc)
    db.flush()
    db.add_all([f_high, f_unassessed])
    db.commit()
    return user, project, doc, [f_high, f_unassessed]


def test_scoring_policy_and_missing_confidence_returns_unassessed(tmp_path: Path) -> None:
    db = _setup_db(tmp_path)
    try:
        _, _, _, findings = _seed_project_and_findings(db)
        scored_high = score_finding_for_risk(findings[0], recurrence_count=1)
        assert scored_high["risk_score"] is not None
        assert scored_high["risk_score"] >= 55.0
        assert scored_high["risk_level"] in {"HIGH", "CRITICAL"}
        assert scored_high["confidence_score"] == 0.92

        scored_unassessed = score_finding_for_risk(findings[1], recurrence_count=1)
        assert scored_unassessed["risk_score"] is None
        assert scored_unassessed["risk_level"] == "UNASSESSED"
    finally:
        db.close()


def test_assess_register_lifecycle_override_concurrency_and_immutability(tmp_path: Path) -> None:
    db = _setup_db(tmp_path)
    try:
        user, project, _, findings = _seed_project_and_findings(db)
        review = create_finding_review(
            db,
            project=project,
            current_user=user,
            payload=ReviewCreateRequest(validation_result_id=findings[0].id),
        )

        run = assess_project_risks(db, project=project, current_user=user)
        assert run.total_findings_inspected == 2
        assert run.risks_created == 1
        assert run.trend_events_recorded >= 1

        risks = db.query(ProjectRiskRecord).filter(ProjectRiskRecord.project_id == project.id).all()
        high_risk = next(r for r in risks if r.validation_result_id == findings[0].id)
        assert high_risk.finding_review_id == review.id
        orig_score = high_risk.system_score
        orig_sys_prio = high_risk.system_priority

        # Override priority preserves system_score and system_priority
        detail = override_risk_priority(
            db,
            risk=high_risk,
            project=project,
            current_user=user,
            payload=RiskOverrideRequest(
                new_priority=RiskPriority.CRITICAL,
                expected_version=high_risk.version,
                justification="Critical highway bridge structure requires immediate action.",
            ),
        )
        assert detail.human_priority_override == "CRITICAL"
        assert detail.effective_priority == "CRITICAL"
        assert detail.system_score == orig_score
        assert detail.system_priority == orig_sys_prio

        # Optimistic concurrency mismatch raises RiskConflictError
        with pytest.raises(RiskConflictError):
            update_risk_metadata(
                db,
                risk=high_risk,
                project=project,
                current_user=user,
                payload=RiskUpdateRequest(expected_version=1, mitigation_notes="Stale version"),
            )

        # Assignment + lifecycle transitions
        detail = assign_risk(
            db,
            risk=high_risk,
            project=project,
            current_user=user,
            payload=RiskAssignmentRequest(
                assigned_to_user_id=user.id,
                expected_version=detail.version,
                justification="Assigning to bridge lead",
            ),
        )
        assert detail.assigned_to_user_id == user.id

        for action, expected_status in [
            (RiskActionName.START_REVIEW, "UNDER_REVIEW"),
            (RiskActionName.PLAN_MITIGATION, "MITIGATION_PLANNED"),
            (RiskActionName.START_MITIGATION, "MITIGATION_IN_PROGRESS"),
            (RiskActionName.START_MONITORING, "MONITORING"),
            (RiskActionName.RESOLVE, "RESOLVED"),
            (RiskActionName.CLOSE, "CLOSED"),
            (RiskActionName.REOPEN, "REOPENED"),
        ]:
            detail = execute_risk_action(
                db,
                risk=high_risk,
                project=project,
                current_user=user,
                payload=RiskActionRequest(
                    action=action,
                    expected_version=detail.version,
                    justification=f"Transitioning via {action.value}",
                ),
            )
            assert detail.status == expected_status

        # Invalid transition from REOPENED -> CLOSE directly raises RiskConflictError
        with pytest.raises(RiskConflictError):
            execute_risk_action(
                db,
                risk=high_risk,
                project=project,
                current_user=user,
                payload=RiskActionRequest(
                    action=RiskActionName.CLOSE,
                    expected_version=detail.version,
                    justification="Invalid jump",
                ),
            )

        history = get_risk_history(db, risk=high_risk)
        assessments = get_risk_assessments(db, risk=high_risk)
        trend_events = db.query(RiskTrendEventRecord).filter(RiskTrendEventRecord.risk_id == high_risk.id).all()
        assert len(history) >= 9
        assert len(assessments) >= 1
        assert len(trend_events) >= 1

        # ORM before_update immutability checks
        assessment_row = db.query(RiskAssessmentRecord).filter(RiskAssessmentRecord.risk_id == high_risk.id).first()
        assert assessment_row is not None
        assessment_row.risk_level = "LOW"
        with pytest.raises(RuntimeError):
            db.flush()
        db.rollback()

        action_row = db.query(RiskActionRecord).filter(RiskActionRecord.risk_id == high_risk.id).first()
        assert action_row is not None
        action_row.justification = "Tampered"
        with pytest.raises(RuntimeError):
            db.flush()
        db.rollback()

        trend_events[0].event_type = "TAMPERED"
        with pytest.raises(RuntimeError):
            db.flush()
        db.rollback()
    finally:
        db.close()
