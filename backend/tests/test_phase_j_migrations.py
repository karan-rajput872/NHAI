"""Phase J tests for Alembic migration 0009, metadata parity, upgrade, downgrade, and immutability."""

from pathlib import Path
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.core.config import BACKEND_ROOT
from app.core.database import Base, create_db_engine
from app.core.migrations import HEAD_REVISION
from app.models.document import DocumentRecord
from app.models.project import ProjectRecord
from app.models.user import UserRecord
import app.models.document  # noqa: F401
import app.models.extracted_entity  # noqa: F401
import app.models.finding_review  # noqa: F401
import app.models.observation  # noqa: F401
import app.models.page  # noqa: F401
import app.models.project  # noqa: F401
import app.models.project_membership  # noqa: F401
import app.models.risk_intelligence  # noqa: F401
import app.models.standard_source  # noqa: F401
import app.models.storage_audit  # noqa: F401
import app.models.table  # noqa: F401
import app.models.user  # noqa: F401
import app.models.validation_result  # noqa: F401


def _alembic_cfg(db_url: str) -> Config:
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


def test_alembic_upgrade_0009_matches_metadata_and_downgrade(tmp_path: Path) -> None:
    db_path = tmp_path / "phase_j_fresh.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    cfg = _alembic_cfg(db_url)

    assert HEAD_REVISION == "0010_phase_n_full_authentication"
    command.upgrade(cfg, "head")

    engine = create_db_engine(db_url)
    try:
        tables = set(inspect(engine).get_table_names())
        assert {
            "project_risks",
            "risk_assessments",
            "risk_actions",
            "risk_correlation_groups",
            "risk_trend_events",
            "risk_explanations",
        }.issubset(tables)

        with engine.connect() as conn:
            ver = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
            assert ver == "0010_phase_n_full_authentication"
            mc = MigrationContext.configure(conn)
            assert compare_metadata(mc, Base.metadata) == []
            assert conn.execute(text("PRAGMA foreign_key_check")).fetchall() == []
            assert conn.execute(text("PRAGMA integrity_check")).scalar_one() == "ok"
            triggers = {
                row[0]
                for row in conn.execute(
                    text("SELECT name FROM sqlite_master WHERE type='trigger'")
                ).fetchall()
            }
            assert {
                "trg_risk_assessments_no_update",
                "trg_risk_assessments_no_delete",
                "trg_risk_actions_no_update",
                "trg_risk_actions_no_delete",
                "trg_risk_trend_events_no_update",
                "trg_risk_trend_events_no_delete",
            }.issubset(triggers)
    finally:
        engine.dispose()

    command.downgrade(cfg, "0008_phase_i_residual_hardening")
    eng_down = create_db_engine(db_url)
    try:
        tables_down = set(inspect(eng_down).get_table_names())
        for tbl in (
            "project_risks",
            "risk_assessments",
            "risk_actions",
            "risk_correlation_groups",
            "risk_trend_events",
            "risk_explanations",
        ):
            assert tbl not in tables_down
    finally:
        eng_down.dispose()


def test_phase_i_0008_upgrades_to_0009_preserving_records(tmp_path: Path) -> None:
    db_path = tmp_path / "phase_i_to_j.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    cfg = _alembic_cfg(db_url)

    command.upgrade(cfg, "0008_phase_i_residual_hardening")
    eng = create_db_engine(db_url)
    with eng.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO users (id, email, hashed_password, full_name, role, is_active, created_at, updated_at) "
                "VALUES ('u-j', 'revj@nhai.gov.in', 'hash', 'Reviewer J', 'REVIEWER', 1, '2026-01-01 00:00:00', '2026-01-01 00:00:00')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO projects (id, name, description, location, highway_number, owner_user_id, project_metadata, created_at, updated_at) "
                "VALUES ('p-j', 'Phase J Project', 'Desc', 'Pune', 'NH-48', 'u-j', '{}', '2026-01-01 00:00:00', '2026-01-01 00:00:00')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO documents (id, project_id, owner_user_id, original_filename, storage_filename, document_type, file_size_bytes, mime_type, "
                "page_count, total_characters, table_count, warning_count, status, extraction_method, extraction_summary, error_message, "
                "uploaded_at, processed_at, created_at, updated_at) "
                "VALUES ('d-j', 'p-j', 'u-j', 'dpr_j.pdf', 'd-j.pdf', 'report', 2048, 'application/pdf', 1, 100, 0, 0, 'completed', "
                "'pymupdf', NULL, NULL, '2026-01-01 00:00:00', '2026-01-01 00:00:00', '2026-01-01 00:00:00', '2026-01-01 00:00:00')"
            )
        )
    eng.dispose()

    command.upgrade(cfg, "head")
    eng_after = create_db_engine(db_url)
    try:
        with Session(eng_after) as db:
            assert db.get(UserRecord, "u-j") is not None
            assert db.get(ProjectRecord, "p-j") is not None
            assert db.get(DocumentRecord, "d-j") is not None
    finally:
        eng_after.dispose()


def test_schema_inspector_and_readiness_detect_stamped_missing_tables(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient
    from app.core.config import Settings, get_settings
    from app.core.migrations import check_runtime_schema_compatibility, inspect_database_schema_revision
    from app.main import create_app

    db_url = f"sqlite:///{(tmp_path / 'broken_stamp.db').as_posix()}"
    cfg = _alembic_cfg(db_url)
    # Upgrade only to 0009, then falsely stamp at 0010 without running 0010 DDL
    command.upgrade(cfg, "0009_phase_j_engineering_intelligence")
    command.stamp(cfg, "0010_phase_n_full_authentication")

    eng = create_db_engine(db_url)
    try:
        report = inspect_database_schema_revision(eng)
        assert report.status == "incompatible"
        assert "refresh_sessions" in report.missing_tables
        assert "users" in report.missing_columns
        assert "is_guest" in report.missing_columns["users"]

        compat = check_runtime_schema_compatibility(eng)
        assert compat["schema_compatible"] is False
        assert compat["migration_current"] is False
    finally:
        eng.dispose()

    test_settings = Settings(
        app_env="test",
        database_url=db_url,
        upload_storage_dir=str(tmp_path / "uploads"),
        temp_upload_dir=str(tmp_path / "tmp"),
        storage_quarantine_dir=str(tmp_path / "quarantine"),
    )
    app = create_app()
    from app.core.database import get_db

    eng2 = create_db_engine(db_url)
    try:
        def _override_db():
            with Session(eng2) as s:
                yield s

        app.dependency_overrides[get_db] = _override_db
        app.dependency_overrides[get_settings] = lambda: test_settings
        client = TestClient(app)
        ready = client.get("/api/v1/health/ready")
        assert ready.status_code == 503
        body = ready.json()
        assert body["status"] == "not_ready"
        assert body["dependencies"]["database"] == "connected"
        assert body["dependencies"]["database_schema"] == "incompatible"
    finally:
        eng2.dispose()

