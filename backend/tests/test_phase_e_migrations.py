"""Phase E tests for Alembic sequential migrations, metadata parity, and offline SQL."""

from pathlib import Path
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import inspect

from app.core.config import BACKEND_ROOT
from app.core.database import Base, create_db_engine
import app.models.document  # noqa: F401
import app.models.extracted_entity  # noqa: F401
import app.models.observation  # noqa: F401
import app.models.page  # noqa: F401
import app.models.project  # noqa: F401
import app.models.standard_source  # noqa: F401
import app.models.table  # noqa: F401
import app.models.validation_result  # noqa: F401


def _alembic_cfg(db_url: str) -> Config:
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


def test_alembic_fresh_sqlite_upgrade_matches_orm_metadata_exactly(tmp_path: Path) -> None:
    db_path = tmp_path / "alembic_fresh.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    cfg = _alembic_cfg(db_url)

    command.upgrade(cfg, "head")

    engine = create_db_engine(db_url)
    try:
        tables = set(inspect(engine).get_table_names())
        expected_tables = {
            "alembic_version",
            "projects",
            "documents",
            "document_pages",
            "document_tables",
            "extracted_entities",
            "standards_sources",
            "validation_results",
            "review_observations",
            "observation_evidences",
        }
        assert expected_tables.issubset(tables)

        with engine.connect() as conn:
            mc = MigrationContext.configure(conn)
            diff = compare_metadata(mc, Base.metadata)
            assert diff == []
    finally:
        engine.dispose()


def test_alembic_sequential_upgrade_and_downgrade_cycle(tmp_path: Path) -> None:
    db_path = tmp_path / "alembic_cycle.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    cfg = _alembic_cfg(db_url)

    command.upgrade(cfg, "0001_stage1_5_core_schema")
    engine = create_db_engine(db_url)
    try:
        assert "projects" not in inspect(engine).get_table_names()

        command.upgrade(cfg, "0002_phase_b_projects")
        assert "projects" in inspect(engine).get_table_names()
        assert "project_id" in {c["name"] for c in inspect(engine).get_columns("documents")}

        command.upgrade(cfg, "0003_phase_c_standards_and_validation_project")
        assert "standards_sources" in inspect(engine).get_table_names()
        assert "project_id" in {c["name"] for c in inspect(engine).get_columns("validation_results")}

        command.upgrade(cfg, "0004_phase_d_layout_metadata")
        assert "layout_metadata" in {c["name"] for c in inspect(engine).get_columns("document_pages")}

        # Reversible downgrade back one step and back to head
        command.downgrade(cfg, "-1")
        assert "layout_metadata" not in {c["name"] for c in inspect(engine).get_columns("document_pages")}

        command.upgrade(cfg, "head")
        assert "layout_metadata" in {c["name"] for c in inspect(engine).get_columns("document_pages")}
    finally:
        engine.dispose()


def test_alembic_offline_sql_generation_for_sqlite_and_postgresql(capsys) -> None:
    sqlite_cfg = _alembic_cfg("sqlite:///:memory:")
    command.upgrade(sqlite_cfg, "0001_stage1_5_core_schema", sql=True)
    sqlite_sql = capsys.readouterr().out
    assert "CREATE TABLE documents" in sqlite_sql

    pg_cfg = _alembic_cfg("postgresql+psycopg://user:pass@localhost:5432/dpr_test")
    command.upgrade(pg_cfg, "head", sql=True)
    pg_sql = capsys.readouterr().out
    assert "CREATE TABLE documents" in pg_sql
    assert "CREATE TABLE standards_sources" in pg_sql
    assert "ALTER TABLE documents ADD COLUMN project_id" in pg_sql
    assert "ALTER TABLE document_pages ADD COLUMN layout_metadata" in pg_sql


def test_alembic_migrated_db_enforces_foreign_keys_set_null_and_cascades(tmp_path: Path) -> None:
    from sqlalchemy.orm import Session
    from app.models.document import DocumentRecord
    from app.models.observation import ObservationEvidenceRecord, ReviewObservationRecord
    from app.models.page import DocumentPageRecord
    from app.models.project import ProjectRecord
    from app.models.validation_result import ValidationResultRecord

    db_path = tmp_path / "alembic_fk.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    command.upgrade(_alembic_cfg(db_url), "head")

    engine = create_db_engine(db_url)
    try:
        with Session(engine) as db:
            proj = ProjectRecord(id="p-fk", name="NH-27")
            doc = DocumentRecord(
                id="d-fk",
                project_id="p-fk",
                original_filename="nh27.pdf",
                storage_filename="nh27-fk.pdf",
                document_type="report",
                file_size_bytes=512,
                mime_type="application/pdf",
            )
            page = DocumentPageRecord(id="pg-fk", document_id="d-fk", page_number=1, extracted_text="text", char_count=4)
            val = ValidationResultRecord(
                id="v-fk",
                document_id="d-fk",
                project_id="p-fk",
                rule_id="VAL-GEO-001",
                rule_name="Geo",
                validation_category="geometry",
                validation_status="PASS",
                summary="OK",
                explanation="OK",
                source_entity_ids=[],
                source_references=[],
            )
            obs = ReviewObservationRecord(
                id="o-fk",
                document_id="d-fk",
                validation_result_id="v-fk",
                observation_code="OBS-1",
                title="Title",
                description="Desc",
                observation_category="geometry",
                severity="MINOR",
                observation_status="PENDING_REVIEW",
                suggested_action="Act",
                technical_basis="IRC",
                confidence=0.9,
                rule_id="VAL-GEO-001",
                rule_version="1.0.0",
            )
            ev = ObservationEvidenceRecord(
                id="ev-fk",
                observation_id="o-fk",
                validation_result_id="v-fk",
                document_id="d-fk",
                document_name="nh27.pdf",
                evidence_type="text",
                field_name="width",
                raw_value="7.0 m",
                source_text="7.0 m",
                extraction_method="regex",
                extraction_confidence=0.9,
                evidence_role="primary",
            )
            db.add(proj)
            db.flush()
            db.add(doc)
            db.flush()
            db.add_all([page, val])
            db.flush()
            db.add(obs)
            db.flush()
            db.add(ev)
            db.commit()

            # Deleting project preserves document & validation result via ON DELETE SET NULL
            db.delete(proj)
            db.commit()
            db.expire_all()
            assert db.get(DocumentRecord, "d-fk").project_id is None
            assert db.get(ValidationResultRecord, "v-fk").project_id is None

            # Deleting document cascades to pages, validation_results, observations, and evidences
            db.delete(db.get(DocumentRecord, "d-fk"))
            db.commit()
            assert db.get(DocumentPageRecord, "pg-fk") is None
            assert db.get(ValidationResultRecord, "v-fk") is None
            assert db.get(ReviewObservationRecord, "o-fk") is None
            assert db.get(ObservationEvidenceRecord, "ev-fk") is None
    finally:
        engine.dispose()


def test_sqlite_migration_failure_propagates_and_does_not_advance_revision(tmp_path: Path) -> None:
    import pytest
    from sqlalchemy import exc as sa_exc, text

    db_path = tmp_path / "alembic_fail.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    cfg = _alembic_cfg(db_url)
    command.upgrade(cfg, "0003_phase_c_standards_and_validation_project")

    # Pre-add layout_metadata so 0004 fails with duplicate column error during migration
    eng_pre = create_db_engine(db_url)
    with eng_pre.begin() as conn:
        conn.execute(text("ALTER TABLE document_pages ADD COLUMN layout_metadata JSON"))
    eng_pre.dispose()

    with pytest.raises(sa_exc.OperationalError):
        command.upgrade(cfg, "head")

    eng = create_db_engine(db_url)
    try:
        with eng.connect() as conn:
            ver = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
            assert ver == "0003_phase_c_standards_and_validation_project"
            assert conn.execute(text("PRAGMA foreign_keys")).scalar_one() == 1
    finally:
        eng.dispose()
