"""Phase G Gate 5 failure-injection, active-lock, and deletion safety tests."""

from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import pytest
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import create_db_engine, init_db
from app.document_processing.pdf_processor import ExtractedPageData
from app.document_processing.table_extractor import TableExtractionSummary
from app.models.document import DocumentRecord
from app.models.storage_audit import StorageCleanupAuditRecord
from app.schemas.document import DocumentType
from app.services import document_service
from app.services.document_service import (
    DatabaseOperationError,
    StorageDeletionError,
    _extract_and_persist,
    delete_document,
)
from app.services.storage_lifecycle_service import (
    dry_run_orphan_cleanup,
    execute_orphan_cleanup,
)
from app.services.storage_service import (
    StorageError,
    delete_stored_file,
    track_active_storage_file,
)


def _setup_db(tmp_path: Path):
    db_path = tmp_path / "cleanup_safety.db"
    engine = create_db_engine(f"sqlite:///{db_path.as_posix()}")
    init_db(engine)
    SessionFactory = sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=Session)
    return engine, SessionFactory


def _insert_doc(db: Session, doc_id: str) -> DocumentRecord:
    doc = DocumentRecord(
        id=doc_id,
        original_filename="test.pdf",
        storage_filename=f"{doc_id}.pdf",
        document_type="report",
        file_size_bytes=128,
        mime_type="application/pdf",
        page_count=1,
        total_characters=10,
        table_count=0,
        warning_count=0,
        status="completed",
        extraction_method="pymupdf",
    )
    db.add(doc)
    db.commit()
    return doc


def test_delete_stored_file_guards_directories_and_protected_names(tmp_path: Path) -> None:
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    (upload_dir / ".quarantine").mkdir()
    (upload_dir / "nested_dir.pdf").mkdir()
    (upload_dir / "dpr_tmp.tmp").write_bytes(b"tmp")

    ok_q, err_q = delete_stored_file(upload_dir, ".quarantine")
    assert not ok_q and err_q is not None

    ok_tmp, err_tmp = delete_stored_file(upload_dir, "dpr_tmp.tmp")
    assert not ok_tmp and err_tmp is not None

    ok_dir, err_dir = delete_stored_file(upload_dir, "nested_dir.pdf")
    assert not ok_dir and err_dir is not None and "directory" in err_dir.lower()
    assert (upload_dir / "nested_dir.pdf").is_dir()

    ok_trav, _ = delete_stored_file(upload_dir, "../escape.pdf")
    assert not ok_trav


def test_delete_document_restores_file_when_db_commit_fails(tmp_path: Path, monkeypatch) -> None:
    engine, SessionFactory = _setup_db(tmp_path)
    upload_dir = tmp_path / "uploads"
    quarantine_dir = tmp_path / "quarantine"
    upload_dir.mkdir()
    doc_id = "11111111-1111-1111-1111-111111111111"
    pdf_path = upload_dir / f"{doc_id}.pdf"
    pdf_path.write_bytes(b"%PDF-1.4\nvaluable-content")

    try:
        with SessionFactory() as db:
            _insert_doc(db, doc_id)

            def _fail_commit():
                raise SQLAlchemyError("simulated commit failure")

            monkeypatch.setattr(db, "commit", _fail_commit)

            with pytest.raises(DatabaseOperationError):
                delete_document(db, doc_id, upload_dir, quarantine_dir)

            # File must be restored back to upload_dir and NOT lost
            assert pdf_path.exists()
            assert pdf_path.read_bytes() == b"%PDF-1.4\nvaluable-content"
            assert not list(quarantine_dir.glob("*"))
    finally:
        engine.dispose()


def test_delete_document_records_audit_when_db_commit_and_restore_both_fail(
    tmp_path: Path, monkeypatch
) -> None:
    engine, SessionFactory = _setup_db(tmp_path)
    upload_dir = tmp_path / "uploads"
    quarantine_dir = tmp_path / "quarantine"
    upload_dir.mkdir()
    doc_id = "22222222-2222-2222-2222-222222222222"
    pdf_path = upload_dir / f"{doc_id}.pdf"
    pdf_path.write_bytes(b"%PDF-1.4\ncontent")

    try:
        with SessionFactory() as db:
            _insert_doc(db, doc_id)

            real_commit = db.commit
            commit_calls = {"count": 0}

            def _fail_first_commit():
                commit_calls["count"] += 1
                if commit_calls["count"] == 1:
                    raise SQLAlchemyError("simulated delete commit failure")
                return real_commit()

            def _fail_restore(**_kwargs):
                raise StorageError("simulated restore failure")

            monkeypatch.setattr(db, "commit", _fail_first_commit)
            monkeypatch.setattr(document_service, "restore_from_quarantine", _fail_restore)

            with pytest.raises(DatabaseOperationError):
                delete_document(db, doc_id, upload_dir, quarantine_dir)

            audits = list(
                db.scalars(
                    select(StorageCleanupAuditRecord).where(
                        StorageCleanupAuditRecord.action == "DELETE_ROLLBACK_RESTORE"
                    )
                ).all()
            )
            assert len(audits) == 1
            assert audits[0].status == "FAILED"
            assert audits[0].error_code == "RESTORE_AFTER_DB_FAILURE_FAILED"
    finally:
        engine.dispose()


def test_delete_document_aborts_if_quarantine_staging_fails(tmp_path: Path, monkeypatch) -> None:
    engine, SessionFactory = _setup_db(tmp_path)
    upload_dir = tmp_path / "uploads"
    quarantine_dir = tmp_path / "quarantine"
    upload_dir.mkdir()
    doc_id = "33333333-3333-3333-3333-333333333333"
    (upload_dir / f"{doc_id}.pdf").write_bytes(b"%PDF-1.4\ncontent")

    try:
        with SessionFactory() as db:
            _insert_doc(db, doc_id)

            def _fail_move(**_kwargs):
                raise StorageError("simulated disk permission error")

            monkeypatch.setattr(document_service, "move_to_quarantine", _fail_move)

            with pytest.raises(StorageDeletionError):
                delete_document(db, doc_id, upload_dir, quarantine_dir)

            assert db.get(DocumentRecord, doc_id) is not None
    finally:
        engine.dispose()


def test_upload_rollback_failure_logs_audit_without_masking_error(
    tmp_path: Path, monkeypatch
) -> None:
    engine, SessionFactory = _setup_db(tmp_path)
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    doc_id = "44444444-4444-4444-4444-444444444444"
    storage_filename = f"{doc_id}.pdf"
    stored_path = upload_dir / storage_filename
    stored_path.write_bytes(b"%PDF-1.4\ncontent")

    try:
        with SessionFactory() as db:
            monkeypatch.setattr(
                document_service,
                "extract_pages_from_path",
                lambda *_a, **_kw: [
                    ExtractedPageData(
                        page_number=1,
                        extracted_text="hello",
                        char_count=5,
                        is_empty_text=False,
                        needs_ocr=False,
                        extraction_status="completed",
                        extraction_method="pymupdf",
                    )
                ],
            )
            monkeypatch.setattr(
                document_service,
                "extract_tables_from_path",
                lambda *_a, **_kw: TableExtractionSummary(pages_inspected=1),
            )

            real_commit = db.commit
            calls = {"n": 0}

            def _fail_first_commit():
                calls["n"] += 1
                if calls["n"] == 1:
                    raise SQLAlchemyError("simulated insert failure")
                return real_commit()

            monkeypatch.setattr(db, "commit", _fail_first_commit)
            monkeypatch.setattr(
                document_service,
                "delete_stored_file",
                lambda *_a, **_kw: (False, "simulated unlink failure"),
            )

            with pytest.raises(DatabaseOperationError):
                _extract_and_persist(
                    db=db,
                    document_id=doc_id,
                    storage_filename=storage_filename,
                    stored_path=stored_path,
                    safe_name="test.pdf",
                    normalized_mime="application/pdf",
                    file_size_bytes=16,
                    document_type=DocumentType.REPORT,
                    storage_dir=upload_dir,
                )

            audits = list(
                db.scalars(
                    select(StorageCleanupAuditRecord).where(
                        StorageCleanupAuditRecord.action == "UPLOAD_ROLLBACK"
                    )
                ).all()
            )
            assert len(audits) == 1
            assert audits[0].status == "FAILED"
            assert audits[0].original_filename == storage_filename
    finally:
        engine.dispose()


def test_active_storage_lock_prevents_orphan_quarantine(tmp_path: Path) -> None:
    engine, SessionFactory = _setup_db(tmp_path)
    upload_dir = tmp_path / "uploads"
    quarantine_dir = tmp_path / "quarantine"
    upload_dir.mkdir()

    active_name = "55555555-5555-5555-5555-555555555555.pdf"
    active_path = upload_dir / active_name
    active_path.write_bytes(b"%PDF-1.4\nin-flight")
    old_ts = (datetime.now(timezone.utc) - timedelta(hours=120)).timestamp()
    os.utime(active_path, (old_ts, old_ts))

    try:
        with SessionFactory() as db:
            with track_active_storage_file(active_name):
                dry = dry_run_orphan_cleanup(
                    db,
                    upload_dir=upload_dir,
                    grace_period_hours=72,
                )
                assert dry.eligible_count == 0
                assert dry.skipped_count == 1
                assert "active" in (dry.candidates[0].skip_reason or "").lower()

                exec_res = execute_orphan_cleanup(
                    db,
                    upload_dir=upload_dir,
                    quarantine_dir=quarantine_dir,
                    grace_period_hours=72,
                    cleanup_enabled=True,
                    confirm=True,
                    actor_user_id=None,
                )
                assert exec_res.quarantined_count == 0
                assert exec_res.skipped_count == 1
                assert active_path.exists()
    finally:
        engine.dispose()
