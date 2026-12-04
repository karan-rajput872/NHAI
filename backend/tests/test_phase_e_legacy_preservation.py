"""Phase E tests for legacy SQLite baseline adoption and 100% data preservation."""

from pathlib import Path
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.core.config import BACKEND_ROOT
from app.core.database import create_db_engine, init_db
from app.core.migrations import HEAD_REVISION, verify_and_stamp_baseline
from app.models.document import DocumentRecord
from app.models.extracted_entity import ExtractedEntityRecord
from app.models.observation import ObservationEvidenceRecord, ReviewObservationRecord
from app.models.page import DocumentPageRecord
from app.models.project import ProjectRecord
from app.models.standard_source import StandardSourceRecord
from app.models.table import DocumentTableRecord
from app.models.validation_result import ValidationResultRecord


def _alembic_cfg(db_url: str) -> Config:
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


def test_baseline_refuses_empty_and_incomplete_databases(tmp_path: Path) -> None:
    # Case A: Fresh empty DB
    empty_db = tmp_path / "empty.db"
    empty_url = f"sqlite:///{empty_db.as_posix()}"
    eng_empty = create_db_engine(empty_url)
    eng_empty.dispose()

    rep_empty = verify_and_stamp_baseline(empty_url, stamp=True)
    assert rep_empty.status == "empty"
    assert rep_empty.stamped is False

    # Case D: Incomplete / damaged schema (missing layout_metadata AND missing core columns)
    bad_db = tmp_path / "incomplete.db"
    bad_url = f"sqlite:///{bad_db.as_posix()}"
    eng_bad = create_db_engine(bad_url)
    with eng_bad.begin() as conn:
        conn.execute(text("CREATE TABLE documents (id VARCHAR(36) PRIMARY KEY)"))
    eng_bad.dispose()

    rep_bad = verify_and_stamp_baseline(bad_url, stamp=True)
    assert rep_bad.status == "incompatible"
    assert rep_bad.stamped is False
    assert len(rep_bad.missing_tables) >= 1


def test_current_init_db_sqlite_adoption_and_idempotency(tmp_path: Path) -> None:
    db_path = tmp_path / "current_init_db.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    engine = create_db_engine(db_url)
    init_db(engine)

    with Session(engine) as db:
        db.add(ProjectRecord(id="p-cur", name="NH-16", highway_number="NH-16", project_metadata={"pkg": "A"}))
        db.add(
            DocumentRecord(
                id="d-cur",
                project_id="p-cur",
                original_filename="nh16.pdf",
                storage_filename="nh16-uuid.pdf",
                document_type="report",
                file_size_bytes=512,
                mime_type="application/pdf",
            )
        )
        db.commit()
    engine.dispose()

    rep = verify_and_stamp_baseline(db_url, stamp=True)
    assert rep.status == "matched"
    assert rep.matched_revision == HEAD_REVISION
    assert rep.stamped is True

    # Re-running refuses duplicate stamping and reports already_stamped
    rep2 = verify_and_stamp_baseline(db_url, stamp=True)
    assert rep2.status == "already_stamped"
    assert rep2.current_alembic_revision == HEAD_REVISION
    assert rep2.stamped is False


def test_older_phase_c_sqlite_adopted_and_upgraded_preserving_all_records(tmp_path: Path) -> None:
    db_path = tmp_path / "legacy_phase_c.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    cfg = _alembic_cfg(db_url)

    # Simulate a pre-Alembic Phase C database (has 0003 schema, lacks alembic_version & layout_metadata)
    command.upgrade(cfg, "0003_phase_c_standards_and_validation_project")
    engine = create_db_engine(db_url)
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE alembic_version"))
        conn.execute(
            text(
                "INSERT INTO projects (id, name, description, location, highway_number, project_metadata, created_at, updated_at) "
                "VALUES ('p-old', 'Legacy NH-48', 'Phase C project', 'Pune', 'NH-48', '{\"lanes\": 4}', '2026-01-01 00:00:00', '2026-01-01 00:00:00')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO documents (id, project_id, original_filename, storage_filename, document_type, file_size_bytes, mime_type, "
                "page_count, total_characters, table_count, warning_count, status, extraction_method, extraction_summary, error_message, "
                "uploaded_at, processed_at, created_at, updated_at) "
                "VALUES ('d-old', 'p-old', 'nh48.pdf', 'd-old.pdf', 'report', 2048, 'application/pdf', 1, 100, 1, 0, 'completed', "
                "'pymupdf', '{\"pages\": 1}', NULL, '2026-01-01 00:00:00', '2026-01-01 00:00:00', '2026-01-01 00:00:00', '2026-01-01 00:00:00')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO document_pages (id, document_id, page_number, extracted_text, char_count, is_empty_text, needs_ocr, "
                "extraction_status, extraction_method, extracted_at, error_message) "
                "VALUES ('pg-old', 'd-old', 1, 'Chainage Km 0+000 to Km 10+000', 31, 0, 0, 'completed', 'pymupdf', '2026-01-01 00:00:00', NULL)"
            )
        )
        conn.execute(
            text(
                "INSERT INTO validation_results (id, document_id, project_id, rule_id, rule_name, validation_category, validation_status, "
                "summary, explanation, expected_value, observed_value, difference, tolerance, source_entity_ids, source_references, "
                "rule_version, evaluated_at, attributes) "
                "VALUES ('v-old', 'd-old', 'p-old', 'VAL-REQ-001', 'Req Check', 'compliance', 'PASS', 'OK', 'Verified', '7.0', '7.0', '0', '0', "
                "'[\"e1\"]', '[{\"page_number\": 1}]', '1.0.0', '2026-01-01 00:00:00', "
                "'{\"evaluation_trace\": {\"source_snapshot\": {\"source_code\": \"IRC-SP-84\"}}}')"
            )
        )
    engine.dispose()

    # Verify & stamp should identify 0003 (NOT head!)
    rep = verify_and_stamp_baseline(db_url, stamp=True)
    assert rep.status == "matched"
    assert rep.matched_revision == "0003_phase_c_standards_and_validation_project"
    assert rep.stamped is True

    # Now upgrade sequentially to head (0004)
    command.upgrade(cfg, "head")

    engine_after = create_db_engine(db_url)
    try:
        assert "layout_metadata" in {c["name"] for c in inspect(engine_after).get_columns("document_pages")}
        with Session(engine_after) as db:
            proj = db.get(ProjectRecord, "p-old")
            doc = db.get(DocumentRecord, "d-old")
            page = db.get(DocumentPageRecord, "pg-old")
            val = db.get(ValidationResultRecord, "v-old")
            assert proj is not None and proj.project_metadata == {"lanes": 4}
            assert doc is not None and doc.project_id == "p-old" and doc.storage_filename == "d-old.pdf"
            assert page is not None and page.extracted_text == "Chainage Km 0+000 to Km 10+000" and page.layout_metadata is None
            assert val is not None and val.project_id == "p-old"
            assert val.attributes["evaluation_trace"]["source_snapshot"]["source_code"] == "IRC-SP-84"
    finally:
        engine_after.dispose()


def test_pre_phase_b_and_phase_b_sqlite_adopted_and_upgraded_preserving_all_records(tmp_path: Path) -> None:
    # 1. Pre-Phase B (0001) populated DB
    pre_b_db = tmp_path / "legacy_pre_b.db"
    pre_b_url = f"sqlite:///{pre_b_db.as_posix()}"
    pre_b_cfg = _alembic_cfg(pre_b_url)
    command.upgrade(pre_b_cfg, "0001_stage1_5_core_schema")

    eng1 = create_db_engine(pre_b_url)
    with eng1.begin() as conn:
        conn.execute(text("DROP TABLE alembic_version"))
        conn.execute(
            text(
                "INSERT INTO documents (id, original_filename, storage_filename, document_type, file_size_bytes, mime_type, "
                "page_count, total_characters, table_count, warning_count, status, extraction_method, extraction_summary, error_message, "
                "uploaded_at, processed_at, created_at, updated_at) "
                "VALUES ('d-pre-b', 'pre_b.pdf', 'd-pre-b.pdf', 'report', 1024, 'application/pdf', 1, 50, 0, 0, 'completed', "
                "'pymupdf', '{\"pages\": 1}', NULL, '2026-01-01 00:00:00', '2026-01-01 00:00:00', '2026-01-01 00:00:00', '2026-01-01 00:00:00')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO document_pages (id, document_id, page_number, extracted_text, char_count, is_empty_text, needs_ocr, "
                "extraction_status, extraction_method, extracted_at, error_message) "
                "VALUES ('pg-pre-b', 'd-pre-b', 1, 'Pre-B text', 10, 0, 0, 'completed', 'pymupdf', '2026-01-01 00:00:00', NULL)"
            )
        )
    eng1.dispose()

    rep1 = verify_and_stamp_baseline(pre_b_url, stamp=True)
    assert rep1.status == "matched"
    assert rep1.matched_revision == "0001_stage1_5_core_schema"
    assert rep1.stamped is True

    command.upgrade(pre_b_cfg, "head")
    eng1_after = create_db_engine(pre_b_url)
    try:
        with Session(eng1_after) as db:
            doc = db.get(DocumentRecord, "d-pre-b")
            page = db.get(DocumentPageRecord, "pg-pre-b")
            assert doc is not None and doc.project_id is None and doc.original_filename == "pre_b.pdf"
            assert page is not None and page.extracted_text == "Pre-B text" and page.layout_metadata is None
    finally:
        eng1_after.dispose()

    # 2. Phase B (0002) populated DB
    phase_b_db = tmp_path / "legacy_phase_b.db"
    phase_b_url = f"sqlite:///{phase_b_db.as_posix()}"
    phase_b_cfg = _alembic_cfg(phase_b_url)
    command.upgrade(phase_b_cfg, "0002_phase_b_projects")

    eng2 = create_db_engine(phase_b_url)
    with eng2.begin() as conn:
        conn.execute(text("DROP TABLE alembic_version"))
        conn.execute(
            text(
                "INSERT INTO projects (id, name, description, location, highway_number, project_metadata, created_at, updated_at) "
                "VALUES ('p-b', 'Phase B NH-2', 'Desc', 'Agra', 'NH-2', '{\"pkg\": 2}', '2026-01-01 00:00:00', '2026-01-01 00:00:00')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO documents (id, project_id, original_filename, storage_filename, document_type, file_size_bytes, mime_type, "
                "page_count, total_characters, table_count, warning_count, status, extraction_method, extraction_summary, error_message, "
                "uploaded_at, processed_at, created_at, updated_at) "
                "VALUES ('d-b', 'p-b', 'phase_b.pdf', 'd-b.pdf', 'report', 2048, 'application/pdf', 1, 80, 0, 0, 'completed', "
                "'pymupdf', NULL, NULL, '2026-01-01 00:00:00', '2026-01-01 00:00:00', '2026-01-01 00:00:00', '2026-01-01 00:00:00')"
            )
        )
    eng2.dispose()

    rep2 = verify_and_stamp_baseline(phase_b_url, stamp=True)
    assert rep2.status == "matched"
    assert rep2.matched_revision == "0002_phase_b_projects"
    assert rep2.stamped is True

    command.upgrade(phase_b_cfg, "head")
    eng2_after = create_db_engine(phase_b_url)
    try:
        assert "standards_sources" in set(inspect(eng2_after).get_table_names())
        with Session(eng2_after) as db:
            proj = db.get(ProjectRecord, "p-b")
            doc = db.get(DocumentRecord, "d-b")
            assert proj is not None and proj.project_metadata == {"pkg": 2}
            assert doc is not None and doc.project_id == "p-b"
    finally:
        eng2_after.dispose()


def test_ambiguous_partial_newer_schema_refused_by_baseline_check(tmp_path: Path) -> None:
    ambig_db = tmp_path / "ambiguous_partial.db"
    ambig_url = f"sqlite:///{ambig_db.as_posix()}"
    command.upgrade(_alembic_cfg(ambig_url), "0002_phase_b_projects")

    eng = create_db_engine(ambig_url)
    with eng.begin() as conn:
        conn.execute(text("DROP TABLE alembic_version"))
        # Add partial 0003 artifact (standards_sources) without validation_results.project_id
        conn.execute(text("CREATE TABLE standards_sources (id VARCHAR(36) PRIMARY KEY)"))
    eng.dispose()

    rep = verify_and_stamp_baseline(ambig_url, stamp=True)
    assert rep.status == "incompatible"
    assert rep.stamped is False
    assert "Ambiguous schema" in rep.message
