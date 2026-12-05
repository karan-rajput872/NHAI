"""Phase J tests for cross-document correlation, SQL analytics, bottlenecks, and risk trends."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import uuid
from sqlalchemy.orm import Session

from app.core.database import Base, create_db_engine
from app.models.document import DocumentRecord
from app.models.finding_review import FindingReviewActionRecord, FindingReviewRecord
from app.models.project import ProjectRecord
from app.models.user import UserRecord
from app.models.validation_result import ValidationResultRecord
from app.services.risk_analytics_service import detect_review_bottlenecks, get_review_analytics
from app.services.risk_correlation_service import correlate_project_risks
from app.services.risk_register_service import assess_project_risks
from app.services.risk_trend_service import get_project_risk_trends


def _setup_db(tmp_path: Path) -> Session:
    db_path = tmp_path / "phase_j_cat.db"
    engine = create_db_engine(f"sqlite:///{db_path.as_posix()}")
    Base.metadata.create_all(bind=engine)
    return Session(engine)


def test_cross_document_correlation_classifications_and_isolation(tmp_path: Path) -> None:
    db = _setup_db(tmp_path)
    try:
        user = UserRecord(
            id=str(uuid.uuid4()),
            email="corr@nhai.gov.in",
            hashed_password="hash",
            full_name="Corr Engineer",
            role="ADMIN",
            is_active=True,
        )
        proj_a = ProjectRecord(
            id=str(uuid.uuid4()),
            name="Project A",
            highway_number="NH-1",
            owner_user_id=user.id,
            project_metadata={},
        )
        proj_b = ProjectRecord(
            id=str(uuid.uuid4()),
            name="Project B",
            highway_number="NH-2",
            owner_user_id=user.id,
            project_metadata={},
        )
        doc_a1 = DocumentRecord(
            id=str(uuid.uuid4()),
            project_id=proj_a.id,
            owner_user_id=user.id,
            original_filename="a1.pdf",
            storage_filename="a1.pdf",
            document_type="report",
            file_size_bytes=100,
            mime_type="application/pdf",
            status="completed",
        )
        doc_a2 = DocumentRecord(
            id=str(uuid.uuid4()),
            project_id=proj_a.id,
            owner_user_id=user.id,
            original_filename="a2.pdf",
            storage_filename="a2.pdf",
            document_type="boq",
            file_size_bytes=100,
            mime_type="application/pdf",
            status="completed",
        )
        doc_b1 = DocumentRecord(
            id=str(uuid.uuid4()),
            project_id=proj_b.id,
            owner_user_id=user.id,
            original_filename="b1.pdf",
            storage_filename="b1.pdf",
            document_type="report",
            file_size_bytes=100,
            mime_type="application/pdf",
            status="completed",
        )
        # Confident match across doc_a1 and doc_a2 on BOQ-101
        f_conf_1 = ValidationResultRecord(
            id=str(uuid.uuid4()),
            document_id=doc_a1.id,
            project_id=proj_a.id,
            rule_id="RULE_BOQ_QTY",
            rule_name="BOQ Quantity Check",
            rule_version="1.0",
            validation_category="boq",
            validation_status="FAIL",
            summary="Mismatch for BOQ-101 concrete quantity.",
            explanation="BOQ-101 concrete quantity differs from estimate.",
            source_references=[{"document_id": doc_a1.id, "confidence": 0.9}],
        )
        f_conf_2 = ValidationResultRecord(
            id=str(uuid.uuid4()),
            document_id=doc_a2.id,
            project_id=proj_a.id,
            rule_id="RULE_BOQ_RATE",
            rule_name="BOQ Rate Check",
            rule_version="1.0",
            validation_category="boq",
            validation_status="FAIL",
            summary="Rate anomaly for BOQ-101 in cost sheet.",
            explanation="BOQ-101 rate exceeds baseline.",
            source_references=[{"document_id": doc_a2.id, "confidence": 0.85}],
        )
        # Ambiguous match: multiple BOQ items in one finding
        f_ambig = ValidationResultRecord(
            id=str(uuid.uuid4()),
            document_id=doc_a1.id,
            project_id=proj_a.id,
            rule_id="RULE_MULTI",
            rule_name="Multi Item Mapping",
            rule_version="1.0",
            validation_category="boq",
            validation_status="REVIEW_REQUIRED",
            summary="Unclear mapping between BOQ-201 and BOQ-202.",
            explanation="Ambiguous BOQ item references.",
            source_references=[{"document_id": doc_a1.id, "confidence": 0.75}],
        )
        # Single-doc isolated finding -> NO_MATCH
        f_iso = ValidationResultRecord(
            id=str(uuid.uuid4()),
            document_id=doc_a1.id,
            project_id=proj_a.id,
            rule_id="RULE_SOLO",
            rule_name="Cover Page Check",
            rule_version="1.0",
            validation_category="completeness",
            validation_status="FAIL",
            summary="Missing cover page signature.",
            explanation="Cover page unsigned.",
            source_references=[{"document_id": doc_a1.id, "confidence": 0.8}],
        )
        # Project B finding with BOQ-101 must NOT correlate with Project A
        f_b = ValidationResultRecord(
            id=str(uuid.uuid4()),
            document_id=doc_b1.id,
            project_id=proj_b.id,
            rule_id="RULE_BOQ_QTY",
            rule_name="BOQ Quantity Check",
            rule_version="1.0",
            validation_category="boq",
            validation_status="FAIL",
            summary="Project B BOQ-101 mismatch.",
            explanation="Project B mismatch.",
            source_references=[{"document_id": doc_b1.id, "confidence": 0.9}],
        )
        db.add(user)
        db.flush()
        db.add_all([proj_a, proj_b])
        db.flush()
        db.add_all([doc_a1, doc_a2, doc_b1])
        db.flush()
        db.add_all([f_conf_1, f_conf_2, f_ambig, f_iso, f_b])
        db.commit()

        assess_project_risks(db, project=proj_a, current_user=user)
        assess_project_risks(db, project=proj_b, current_user=user)

        groups_a = correlate_project_risks(db, project=proj_a)
        classifications_a = {g.match_classification for g in groups_a}
        assert "CONFIDENT_MATCH" in classifications_a
        assert "AMBIGUOUS_MATCH" in classifications_a
        assert "NO_MATCH" in classifications_a

        # Verify Project B doc ID never leaks into Project A correlation groups
        for g in groups_a:
            assert doc_b1.id not in (g.source_document_ids or [])
    finally:
        db.close()


def test_review_analytics_bottlenecks_and_risk_trends(tmp_path: Path) -> None:
    db = _setup_db(tmp_path)
    try:
        user = UserRecord(
            id=str(uuid.uuid4()),
            email="ana@nhai.gov.in",
            hashed_password="hash",
            full_name="Analytics Eng",
            role="ADMIN",
            is_active=True,
        )
        project = ProjectRecord(
            id=str(uuid.uuid4()),
            name="Analytics NH-8",
            highway_number="NH-8",
            owner_user_id=user.id,
            project_metadata={},
        )
        doc = DocumentRecord(
            id=str(uuid.uuid4()),
            project_id=project.id,
            owner_user_id=user.id,
            original_filename="dpr.pdf",
            storage_filename="dpr.pdf",
            document_type="report",
            file_size_bytes=512,
            mime_type="application/pdf",
            status="completed",
        )
        f1 = ValidationResultRecord(
            id=str(uuid.uuid4()),
            document_id=doc.id,
            project_id=project.id,
            rule_id="RULE_A",
            rule_name="Structure Check",
            rule_version="1.0",
            validation_category="structure",
            validation_status="FAIL",
            summary="High risk finding",
            explanation="High risk structural finding.",
            source_references=[{"document_id": doc.id, "confidence": 0.95}],
        )
        now = datetime.now(timezone.utc)
        r_open = FindingReviewRecord(
            id=str(uuid.uuid4()),
            project_id=project.id,
            primary_document_id=doc.id,
            validation_result_id=f1.id,
            finding_fingerprint="fp-1",
            rule_id="RULE_A",
            rule_version="1.0",
            validation_category="TECHNICAL",
            status="OPEN",
            assigned_to_user_id=None,
            finding_snapshot={"desc": "High risk finding"},
            created_at=now - timedelta(hours=10),
        )
        r_reopened = FindingReviewRecord(
            id=str(uuid.uuid4()),
            project_id=project.id,
            primary_document_id=doc.id,
            validation_result_id=None,
            finding_fingerprint="fp-2",
            rule_id="RULE_B",
            rule_version="1.0",
            validation_category="BOQ",
            status="REOPENED",
            assigned_to_user_id=user.id,
            finding_snapshot={"desc": "Reopened finding"},
            created_at=now - timedelta(hours=20),
        )
        r_resolved = FindingReviewRecord(
            id=str(uuid.uuid4()),
            project_id=project.id,
            primary_document_id=doc.id,
            validation_result_id=None,
            finding_fingerprint="fp-3",
            rule_id="RULE_C",
            rule_version="1.0",
            validation_category="BOQ",
            status="RESOLVED",
            assigned_to_user_id=user.id,
            finding_snapshot={"desc": "Resolved finding"},
            created_at=now - timedelta(hours=12),
            resolved_at=now - timedelta(hours=4),
        )
        db.add(user)
        db.flush()
        db.add(project)
        db.flush()
        db.add(doc)
        db.flush()
        db.add(f1)
        db.flush()
        db.add_all([r_open, r_reopened, r_resolved])
        db.flush()

        db.add_all([
            FindingReviewActionRecord(
                id=str(uuid.uuid4()),
                review_id=r_reopened.id,
                actor_user_id=user.id,
                action_type="REOPEN",
                previous_status="RESOLVED",
                new_status="REOPENED",
                justification="Reopened 1",
            ),
            FindingReviewActionRecord(
                id=str(uuid.uuid4()),
                review_id=r_reopened.id,
                actor_user_id=user.id,
                action_type="REQUEST_CORRECTION",
                previous_status="IN_REVIEW",
                new_status="CORRECTION_REQUESTED",
                justification="Corr 1",
            ),
            FindingReviewActionRecord(
                id=str(uuid.uuid4()),
                review_id=r_reopened.id,
                actor_user_id=user.id,
                action_type="REQUEST_CORRECTION",
                previous_status="IN_REVIEW",
                new_status="CORRECTION_REQUESTED",
                justification="Corr 2",
            ),
            FindingReviewActionRecord(
                id=str(uuid.uuid4()),
                review_id=r_resolved.id,
                actor_user_id=user.id,
                action_type="RESOLVE",
                previous_status="IN_REVIEW",
                new_status="RESOLVED",
                justification="Resolved",
                created_at=now - timedelta(hours=4),
            ),
        ])
        db.commit()

        # Assess risks -> links r_open to high risk
        assess_project_risks(db, project=project, current_user=user)

        analytics = get_review_analytics(db, project=project, window_days=30)
        assert analytics.total_reviews == 3
        assert analytics.unassigned_reviews == 1
        assert analytics.time_unit == "calendar_hours"
        assert analytics.avg_time_to_resolution_hours == 8.0
        assert analytics.median_time_to_resolution_hours == 8.0

        bottlenecks = detect_review_bottlenecks(db, project=project)
        b_types = {b.bottleneck_type for b in bottlenecks.items}
        assert "UNASSIGNED_OPEN_REVIEW" in b_types
        assert "AWAITING_FIRST_ACTION" in b_types
        assert "REPEATEDLY_REOPENED" in b_types
        assert "REPEATED_CORRECTION_REQUESTS" in b_types
        assert "HIGH_PRIORITY_RISK_AWAITING_REVIEW" in b_types

        # Delete finding f1 and reassess -> DISAPPEARED trend event
        db.delete(f1)
        db.commit()
        assess_project_risks(db, project=project, current_user=user)

        trends = get_project_risk_trends(db, project=project)
        assert trends.baseline_at is not None
        assert "NEW_RISK" in trends.counts_by_event_type
        assert "FINDING_DISAPPEARED" in trends.counts_by_event_type
        assert len(trends.model_versions_observed) >= 1
    finally:
        db.close()
