"""SQLite database, foreign-key, cascade, rollback, and persistence tests."""

from pathlib import Path
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import create_db_engine, init_db
from app.models.document import DocumentRecord
from app.models.page import DocumentPageRecord
from app.models.table import DocumentTableRecord


def _make_session_factory(db_path: Path):
    engine = create_db_engine(f"sqlite:///{db_path.as_posix()}")
    init_db(engine)
    return engine, sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=Session)


def test_database_init_and_foreign_keys_enabled(tmp_path: Path) -> None:
    db_path = tmp_path / "test_fk.db"
    engine, SessionFactory = _make_session_factory(db_path)
    try:
        with SessionFactory() as db:
            fk_status = db.execute(text("PRAGMA foreign_keys")).scalar_one()
            assert fk_status == 1

            orphan_page = DocumentPageRecord(
                document_id="non-existent-doc-id",
                page_number=1,
                extracted_text="hello",
                char_count=5,
            )
            db.add(orphan_page)
            with pytest.raises(IntegrityError):
                db.commit()
            db.rollback()
    finally:
        engine.dispose()


def test_persistence_across_sessions_and_cascade_delete(tmp_path: Path) -> None:
    db_path = tmp_path / "test_persist.db"
    engine, SessionFactory = _make_session_factory(db_path)
    try:
        with SessionFactory() as db1:
            doc = DocumentRecord(
                id="11111111-1111-1111-1111-111111111111",
                original_filename="nhai_dpr.pdf",
                storage_filename="11111111-1111-1111-1111-111111111111.pdf",
                document_type="report",
                file_size_bytes=1024,
                mime_type="application/pdf",
                page_count=1,
                total_characters=12,
                table_count=1,
                status="completed",
            )
            page = DocumentPageRecord(
                document_id=doc.id,
                page_number=1,
                extracted_text="Highway text",
                char_count=12,
            )
            table = DocumentTableRecord(
                document_id=doc.id,
                page_number=1,
                table_index=1,
                row_count=2,
                column_count=2,
                table_data={"raw_rows": [["A", "B"], ["1", "2"]], "normalized_rows": [["A", "B"], ["1", "2"]]},
            )
            db1.add_all([doc, page, table])
            db1.commit()

        # Verify persistence in a brand-new session
        with SessionFactory() as db2:
            fetched = db2.get(DocumentRecord, "11111111-1111-1111-1111-111111111111")
            assert fetched is not None
            assert fetched.original_filename == "nhai_dpr.pdf"
            assert len(fetched.pages) == 1
            assert len(fetched.tables) == 1

            # Delete document and verify cascade removes pages and tables
            db2.delete(fetched)
            db2.commit()

        with SessionFactory() as db3:
            assert db3.get(DocumentRecord, "11111111-1111-1111-1111-111111111111") is None
            page_count = db3.execute(text("SELECT COUNT(*) FROM document_pages")).scalar_one()
            table_count = db3.execute(text("SELECT COUNT(*) FROM document_tables")).scalar_one()
            assert page_count == 0
            assert table_count == 0
    finally:
        engine.dispose()


def test_transaction_rollback_leaves_no_partial_record(tmp_path: Path) -> None:
    db_path = tmp_path / "test_rollback.db"
    engine, SessionFactory = _make_session_factory(db_path)
    try:
        with SessionFactory() as db:
            doc = DocumentRecord(
                id="22222222-2222-2222-2222-222222222222",
                original_filename="rollback.pdf",
                storage_filename="22222222-2222-2222-2222-222222222222.pdf",
                document_type="boq",
                file_size_bytes=512,
                mime_type="application/pdf",
            )
            db.add(doc)
            db.rollback()

        with SessionFactory() as db_check:
            assert db_check.get(DocumentRecord, "22222222-2222-2222-2222-222222222222") is None
    finally:
        engine.dispose()
