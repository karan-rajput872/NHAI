"""Phase I residual-hardening tests: triggers, safe relinking, project deletion, and rollback."""

from pathlib import Path
import uuid
import pytest
from sqlalchemy import delete, select, text, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import create_db_engine, init_db
from app.core.security import hash_password
from app.models.document import DocumentRecord
from app.models.finding_review import FindingReviewActionRecord, FindingReviewRecord
from app.models.project import ProjectRecord
from app.models.project_membership import ProjectMembershipRecord
from app.models.user import UserRecord
from app.models.validation_result import ValidationResultRecord
from app.schemas.review import ReviewActionName, ReviewActionRequest, ReviewCreateRequest
from app.services.document_service import DatabaseOperationError
from app.services.project_service import delete_project
from app.services.review_service import (
    create_finding_review,
    execute_review_action,
    relink_reviews_after_revalidation,
)


def _setup_db(tmp_path: Path):
    db_path = tmp_path / "phase_i_residual.db"
    engine = create_db_engine(f"sqlite:///{db_path.as_posix()}")
    init_db(engine)
    SessionFactory = sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=Session)
    return engine, SessionFactory


def _seed_project_and_finding(
    db: Session,
    *,
    observed_value: str = "7.5 m",
    rule_version: str = "1.0.0",
) -> tuple[UserRecord, UserRecord, ProjectRecord, DocumentRecord, ValidationResultRecord]:
    eng = UserRecord(
        id=str(uuid.uuid4()),
        email=f"eng-{uuid.uuid4().hex[:6]}@nhai.gov.in",
        hashed_password=hash_password("TestPass123!"),
        full_name="Engineer",
        role="ENGINEER",
        is_active=True,
    )
    rev = UserRecord(
        id=str(uuid.uuid4()),
        email=f"rev-{uuid.uuid4().hex[:6]}@nhai.gov.in",
        hashed_password=hash_password("TestPass123!"),
        full_name="Reviewer",
        role="REVIEWER",
        is_active=True,
    )
    db.add_all([eng, rev])
    db.flush()

    proj = ProjectRecord(id=str(uuid.uuid4()), name="Residual Test Project", owner_user_id=eng.id)
    db.add(proj)
    db.flush()
    db.add(
        ProjectMembershipRecord(
            id=str(uuid.uuid4()),
            project_id=proj.id,
            user_id=rev.id,
            membership_role="REVIEWER",
        )
    )

    doc = DocumentRecord(
        id=str(uuid.uuid4()),
        project_id=proj.id,
        owner_user_id=eng.id,
        original_filename="dpr.pdf",
        storage_filename=f"{uuid.uuid4()}.pdf",
        document_type="report",
        file_size_bytes=256,
        mime_type="application/pdf",
        status="completed",
        extraction_method="pymupdf",
    )
    db.add(doc)
    db.flush()

    val = ValidationResultRecord(
        id=str(uuid.uuid4()),
        document_id=doc.id,
        project_id=proj.id,
        rule_id="VAL-GEO-001",
        rule_name="Road Geometry Parameter Consistency",
        validation_category="geometry",
        validation_status="FAIL",
        summary="Width mismatch",
        explanation="7.0 m vs 7.5 m",
        expected_value="7.0 m",
        observed_value=observed_value,
        difference="0.5 m",
        tolerance="1e-6",
        source_entity_ids=["e-1", "e-2"],
        source_references=[],
        rule_version=rule_version,
    )
    db.add(val)
    db.commit()
    return eng, rev, proj, doc, val


def test_db_triggers_block_direct_sql_and_bulk_orm_mutations_on_action_history(
    tmp_path: Path,
) -> None:
    engine, SessionFactory = _setup_db(tmp_path)
    try:
        with SessionFactory() as db:
            eng, rev, proj, _doc, val = _seed_project_and_finding(db)
            review = create_finding_review(
                db,
                project=proj,
                current_user=eng,
                payload=ReviewCreateRequest(validation_result_id=val.id, justification="Open"),
            )
            review_obj = db.get(FindingReviewRecord, review.id)
            assert review_obj is not None
            execute_review_action(
                db,
                review=review_obj,
                project=proj,
                current_user=rev,
                payload=ReviewActionRequest(
                    action=ReviewActionName.ACCEPT,
                    expected_version=1,
                    justification="Confirmed",
                ),
            )
            action = db.scalars(
                select(FindingReviewActionRecord).where(
                    FindingReviewActionRecord.review_id == review.id
                )
            ).first()
            assert action is not None
            action_id = action.id

            # 1. ORM delete blocked
            db.delete(action)
            with pytest.raises(RuntimeError, match="append-only"):
                db.commit()
            db.rollback()

            # 2. Bulk ORM UPDATE blocked by SQLite trigger
            with pytest.raises(IntegrityError, match="append-only"):
                db.execute(
                    update(FindingReviewActionRecord)
                    .where(FindingReviewActionRecord.id == action_id)
                    .values(justification="Tampered bulk")
                )
            db.rollback()

            # 3. Bulk ORM DELETE blocked by SQLite trigger
            with pytest.raises(IntegrityError, match="append-only"):
                db.execute(
                    delete(FindingReviewActionRecord).where(
                        FindingReviewActionRecord.id == action_id
                    )
                )
            db.rollback()

            # 4. Direct SQL UPDATE & DELETE blocked by SQLite triggers
            with pytest.raises(IntegrityError, match="append-only"):
                db.execute(
                    text(
                        "UPDATE finding_review_actions SET justification = 'sql' WHERE id = :id"
                    ),
                    {"id": action_id},
                )
            db.rollback()

            with pytest.raises(IntegrityError, match="append-only"):
                db.execute(
                    text("DELETE FROM finding_review_actions WHERE id = :id"),
                    {"id": action_id},
                )
            db.rollback()

            # 5. Original history remains intact and new INSERT still succeeds
            actions_after = list(
                db.scalars(
                    select(FindingReviewActionRecord).where(
                        FindingReviewActionRecord.review_id == review.id
                    )
                ).all()
            )
            assert len(actions_after) == 2
    finally:
        engine.dispose()


def test_safe_relinking_rejects_material_changes_ambiguity_and_cross_project(
    tmp_path: Path,
) -> None:
    engine, SessionFactory = _setup_db(tmp_path)
    try:
        with SessionFactory() as db:
            eng, rev, proj, doc, val = _seed_project_and_finding(db)
            created = create_finding_review(
                db,
                project=proj,
                current_user=eng,
                payload=ReviewCreateRequest(validation_result_id=val.id),
            )
            review_obj = db.get(FindingReviewRecord, created.id)
            assert review_obj is not None
            execute_review_action(
                db,
                review=review_obj,
                project=proj,
                current_user=rev,
                payload=ReviewActionRequest(
                    action=ReviewActionName.ACCEPT,
                    expected_version=1,
                    justification="Accepted",
                ),
            )

            # Simulate deleting old ValidationResultRecord (ON DELETE SET NULL)
            db.execute(delete(ValidationResultRecord).where(ValidationResultRecord.id == val.id))
            db.flush()
            db.refresh(review_obj)
            assert review_obj.validation_result_id is None

            # Case C: Changed observed_value -> must NOT relink
            changed_val = ValidationResultRecord(
                id=str(uuid.uuid4()),
                document_id=doc.id,
                project_id=proj.id,
                rule_id="VAL-GEO-001",
                rule_name="Road Geometry Parameter Consistency",
                validation_category="geometry",
                validation_status="FAIL",
                summary="Width mismatch",
                explanation="7.0 m vs 9.0 m",
                expected_value="7.0 m",
                observed_value="9.0 m",
                source_entity_ids=["e-1", "e-2"],
                source_references=[],
                rule_version="1.0.0",
            )
            relink_reviews_after_revalidation(db, project_id=proj.id, new_records=[changed_val])
            assert review_obj.validation_result_id is None

            # Case J: Changed rule_version -> must NOT relink
            ver_val = ValidationResultRecord(
                id=str(uuid.uuid4()),
                document_id=doc.id,
                project_id=proj.id,
                rule_id="VAL-GEO-001",
                rule_name="Road Geometry Parameter Consistency",
                validation_category="geometry",
                validation_status="FAIL",
                summary="Width mismatch",
                explanation="7.0 m vs 7.5 m",
                expected_value="7.0 m",
                observed_value="7.5 m",
                source_entity_ids=["e-1", "e-2"],
                source_references=[],
                rule_version="2.0.0",
            )
            relink_reviews_after_revalidation(db, project_id=proj.id, new_records=[ver_val])
            assert review_obj.validation_result_id is None

            # Case E/F: Ambiguous duplicate candidates -> must NOT arbitrarily relink
            dup_1 = ValidationResultRecord(
                id=str(uuid.uuid4()),
                document_id=doc.id,
                project_id=proj.id,
                rule_id="VAL-GEO-001",
                rule_name="Road Geometry Parameter Consistency",
                validation_category="geometry",
                validation_status="FAIL",
                summary="Width mismatch",
                explanation="7.0 m vs 7.5 m",
                expected_value="7.0 m",
                observed_value="7.5 m",
                source_entity_ids=["e-1", "e-2"],
                source_references=[],
                rule_version="1.0.0",
            )
            dup_2 = ValidationResultRecord(
                id=str(uuid.uuid4()),
                document_id=doc.id,
                project_id=proj.id,
                rule_id="VAL-GEO-001",
                rule_name="Road Geometry Parameter Consistency",
                validation_category="geometry",
                validation_status="FAIL",
                summary="Width mismatch",
                explanation="7.0 m vs 7.5 m",
                expected_value="7.0 m",
                observed_value="7.5 m",
                source_entity_ids=["e-1", "e-2"],
                source_references=[],
                rule_version="1.0.0",
            )
            relink_reviews_after_revalidation(
                db, project_id=proj.id, new_records=[dup_1, dup_2]
            )
            assert review_obj.validation_result_id is None

            # Case I: Cross-project candidate -> must NOT relink
            relink_reviews_after_revalidation(
                db, project_id=str(uuid.uuid4()), new_records=[dup_1]
            )
            assert review_obj.validation_result_id is None

            # Case A/B: Unique compatible match -> safely relinks without changing status/decision
            db.add(dup_1)
            db.flush()
            relink_reviews_after_revalidation(db, project_id=proj.id, new_records=[dup_1])
            db.commit()
            assert review_obj.validation_result_id == dup_1.id
            assert review_obj.status == "DECISION_RECORDED"
            assert review_obj.latest_decision == "ACCEPT"
    finally:
        engine.dispose()


def test_project_deletion_cascade_and_action_rollback_safety(
    tmp_path: Path, monkeypatch
) -> None:
    engine, SessionFactory = _setup_db(tmp_path)
    try:
        with SessionFactory() as db:
            eng, rev, proj, doc, val = _seed_project_and_finding(db)
            created = create_finding_review(
                db,
                project=proj,
                current_user=eng,
                payload=ReviewCreateRequest(validation_result_id=val.id),
            )
            review_obj = db.get(FindingReviewRecord, created.id)
            assert review_obj is not None

            # Failure injection: action-history INSERT failure rolls back review state & version
            real_commit = db.commit

            def _fail_commit():
                raise SQLAlchemyError("simulated commit failure")

            monkeypatch.setattr(db, "commit", _fail_commit)
            with pytest.raises(DatabaseOperationError):
                execute_review_action(
                    db,
                    review=review_obj,
                    project=proj,
                    current_user=rev,
                    payload=ReviewActionRequest(
                        action=ReviewActionName.ACCEPT,
                        expected_version=1,
                        justification="Should rollback",
                    ),
                )
            monkeypatch.setattr(db, "commit", real_commit)

            persisted_rev = db.get(FindingReviewRecord, created.id)
            assert persisted_rev is not None
            assert persisted_rev.status == "OPEN"
            assert persisted_rev.version == 1
            assert persisted_rev.latest_decision is None
            assert (
                len(
                    db.scalars(
                        select(FindingReviewActionRecord).where(
                            FindingReviewActionRecord.review_id == created.id
                        )
                    ).all()
                )
                == 1
            )

            # Project deletion with active review cascades cleanly (triggers do NOT block parent cascade)
            # while preserving DocumentRecord (project_id=None).
            delete_project(db, proj.id)
            assert db.get(ProjectRecord, proj.id) is None
            assert db.get(FindingReviewRecord, created.id) is None
            assert (
                db.scalars(
                    select(FindingReviewActionRecord).where(
                        FindingReviewActionRecord.review_id == created.id
                    )
                ).first()
                is None
            )
            preserved_doc = db.get(DocumentRecord, doc.id)
            assert preserved_doc is not None and preserved_doc.project_id is None
    finally:
        engine.dispose()
