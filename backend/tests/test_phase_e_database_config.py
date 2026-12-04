"""Phase E tests for URL normalization, engine factory, startup guard, session recovery, and model compatibility."""

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import exc as sa_exc, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, normalize_database_url
from app.core.database import _set_sqlite_pragma, create_db_engine, init_db
from app.main import create_app
from app.models.document import DocumentRecord
from app.models.extracted_entity import ExtractedEntityRecord
from app.models.observation import ObservationEvidenceRecord, ReviewObservationRecord
from app.models.page import DocumentPageRecord
from app.models.project import ProjectRecord
from app.models.standard_source import StandardSourceRecord
from app.models.table import DocumentTableRecord
from app.models.validation_result import ValidationResultRecord


def test_normalize_database_url_variants_and_special_characters() -> None:
    assert normalize_database_url("sqlite:///:memory:") == "sqlite:///:memory:"
    assert (
        normalize_database_url("postgres://user:p%40ss%3A1%2F2%23@db.host:5432/nhai?sslmode=require")
        == "postgresql+psycopg://user:p%40ss%3A1%2F2%23@db.host:5432/nhai?sslmode=require"
    )
    assert (
        normalize_database_url("postgresql://user:secret@db.host:5432/nhai?sslmode=verify-full&application_name=dpr")
        == "postgresql+psycopg://user:secret@db.host:5432/nhai?application_name=dpr&sslmode=verify-full"
    )
    assert (
        normalize_database_url("postgresql+psycopg://user:secret@db.host:5432/nhai")
        == "postgresql+psycopg://user:secret@db.host:5432/nhai"
    )

    with pytest.raises(ValueError) as empty_exc:
        normalize_database_url("   ")
    assert "empty" in str(empty_exc.value).lower()

    secret = "SuperSecretPass99"
    with pytest.raises(ValueError) as bad_exc:
        normalize_database_url(f"not a valid url://{secret}@host")
    assert secret not in str(bad_exc.value)


def test_should_auto_init_db_production_safety_guard() -> None:
    dev_default = Settings(app_env="development")
    assert dev_default.should_auto_init_db is True

    dev_disabled = Settings(app_env="development", db_auto_init=False)
    assert dev_disabled.should_auto_init_db is False

    # Even if db_auto_init=True is set, production must never auto-run create_all/migrations
    prod_guarded = Settings(
        app_env="production",
        db_auto_init=True,
        cors_origins="https://dpr.nhai.gov.in",
        jwt_secret_key="test-prod-jwt-secret-key-at-least-32-chars",
    )
    assert prod_guarded.should_auto_init_db is False


def test_sqlite_pragma_listener_ignores_non_sqlite_connections() -> None:
    fake_pg_conn = MagicMock()
    type(fake_pg_conn).__module__ = "psycopg"
    _set_sqlite_pragma(fake_pg_conn, None)
    fake_pg_conn.cursor.assert_not_called()


def test_postgres_engine_object_can_be_constructed_without_connecting() -> None:
    eng = create_db_engine(
        "postgresql+psycopg://user:pass@localhost:5432/nonexistent_dpr",
        pool_size=4,
        max_overflow=6,
        pool_timeout=15,
        pool_recycle=900,
        pool_pre_ping=True,
        connect_timeout=5,
    )
    try:
        assert eng.dialect.name == "postgresql"
        assert eng.dialect.driver == "psycopg"
    finally:
        eng.dispose()


def test_session_recovery_after_constraint_violation_and_model_types(tmp_path: Path) -> None:
    db_path = tmp_path / "phase_e_models.db"
    engine = create_db_engine(f"sqlite:///{db_path.as_posix()}")
    init_db(engine)
    SessionFactory = sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=Session)

    try:
        with SessionFactory() as db:
            proj = ProjectRecord(
                id="p-1",
                name="NH-44 Widening",
                location="Delhi-Agra",
                highway_number="NH-44",
                project_metadata={"lanes": 6, "length_km": "125.375"},
            )
            doc = DocumentRecord(
                id="d-1",
                project_id="p-1",
                original_filename="nh44.pdf",
                storage_filename="unique-nh44.pdf",
                document_type="report",
                file_size_bytes=4096,
                mime_type="application/pdf",
                extraction_summary={"pages": 10},
            )
            page = DocumentPageRecord(
                id="pg-1",
                document_id="d-1",
                page_number=1,
                extracted_text="Carriageway width: 7.00 m",
                char_count=25,
                is_empty_text=False,
                needs_ocr=False,
                layout_metadata={"is_two_column": True, "ocr_regions": [{"bbox": [10, 20, 100, 200], "confidence": 0.72}]},
            )
            tbl = DocumentTableRecord(
                id="tb-1",
                document_id="d-1",
                page_number=1,
                table_index=0,
                row_count=1,
                column_count=2,
                table_data={"headers": ["Item", "Amount"], "rows": [["1.01", "1234567.89"]]},
            )
            ent = ExtractedEntityRecord(
                id="e-1",
                document_id="d-1",
                entity_type="boq_schedule",
                field_name="boq_item",
                raw_value="1234567.89",
                normalized_value=str(Decimal("1234567.8901")),
                normalized_unit="inr",
                attributes={"logical_table_id": "lt-1", "ocr_derived": False},
                page_number=1,
                source_table_id="tb-1",
                source_row_index=0,
                source_text="1.01 | 1234567.89",
                extraction_method="table_header_row",
                confidence=0.95,
                extraction_status="extracted",
            )
            std = StandardSourceRecord(
                id="s-1",
                source_code="IRC-SP-84-2019-CL4",
                authority="IRC",
                document_title="Manual of Specifications & Standards for Four Laning",
                document_code="IRC:SP:84",
                edition="2019",
                publication_year=2019,
                requirement_summary="Minimum carriageway width",
                verification_status="SOURCE_VERIFIED",
                applicability_conditions={"highway_class": "4-lane"},
                verified_at=datetime.now(timezone.utc),
            )
            val = ValidationResultRecord(
                id="v-1",
                document_id="d-1",
                project_id="p-1",
                rule_id="VAL-GEO-001",
                rule_name="Road Geometry Check",
                validation_category="geometry",
                validation_status="PASS",
                summary="Consistent",
                explanation="All values match",
                source_entity_ids=["e-1"],
                source_references=[{"entity_id": "e-1", "page_number": 1}],
                attributes={"evaluation_trace": {"confidence_assessment": {"downgraded_to_review": False}}},
            )
            obs = ReviewObservationRecord(
                id="o-1",
                document_id="d-1",
                validation_result_id="v-1",
                observation_code="OBS-001",
                title="Check shoulder",
                description="Verify paved shoulder width",
                observation_category="geometry",
                severity="MINOR",
                observation_status="PENDING_REVIEW",
                suggested_action="Confirm drawing",
                technical_basis="IRC:SP:84",
                confidence=0.9,
                rule_id="VAL-GEO-001",
                rule_version="1.0.0",
            )
            ev = ObservationEvidenceRecord(
                id="ev-1",
                observation_id="o-1",
                validation_result_id="v-1",
                source_entity_id="e-1",
                document_id="d-1",
                document_name="nh44.pdf",
                page_number=1,
                source_table_id="tb-1",
                source_row_index=0,
                evidence_type="table",
                field_name="boq_item",
                raw_value="1234567.89",
                normalized_value="1234567.8901",
                normalized_unit="inr",
                source_text="1.01 | 1234567.89",
                extraction_method="table_header_row",
                extraction_confidence=0.95,
                evidence_role="primary",
            )
            db.add_all([proj, doc, page, tbl, std])
            db.flush()
            db.add_all([ent, val])
            db.flush()
            db.add(obs)
            db.flush()
            db.add(ev)
            db.commit()

            # Trigger unique constraint violation, rollback, and reuse session
            dup = DocumentRecord(
                id="d-dup",
                original_filename="dup.pdf",
                storage_filename="unique-nh44.pdf",
                document_type="report",
                file_size_bytes=100,
                mime_type="application/pdf",
            )
            db.add(dup)
            with pytest.raises(sa_exc.IntegrityError):
                db.commit()
            db.rollback()

            # Session remains usable after rollback
            fetched_ent = db.get(ExtractedEntityRecord, "e-1")
            assert fetched_ent is not None
            assert Decimal(fetched_ent.normalized_value) == Decimal("1234567.8901")

            # Deleting project sets documents.project_id and validation_results.project_id to NULL
            db.delete(proj)
            db.commit()
            db.expire_all()
            fetched_doc = db.get(DocumentRecord, "d-1")
            fetched_val = db.get(ValidationResultRecord, "v-1")
            assert fetched_doc is not None and fetched_doc.project_id is None
            assert fetched_val is not None and fetched_val.project_id is None
    finally:
        engine.dispose()


def test_production_lifespan_does_not_auto_create_tables(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "prod_no_auto_init.db"
    prod_settings = Settings(
        app_env="production",
        cors_origins="https://dpr.nhai.gov.in",
        database_url=f"sqlite:///{db_path.as_posix()}",
        db_auto_init=True,
        jwt_secret_key="test-prod-jwt-secret-key-at-least-32-chars",
    )
    monkeypatch.setattr("app.main.get_settings", lambda: prod_settings)
    with patch("app.main.bootstrap_fresh_dev_db_if_empty") as mock_bootstrap:
        app = create_app()
        with TestClient(app):
            pass
        mock_bootstrap.assert_not_called()


def test_bootstrap_fresh_dev_db_never_modifies_existing_or_alembic_db(tmp_path: Path) -> None:
    from app.core.database import bootstrap_fresh_dev_db_if_empty

    # 1. Empty DB -> bootstrapped_empty
    empty_db = tmp_path / "dev_empty.db"
    eng_empty = create_db_engine(f"sqlite:///{empty_db.as_posix()}")
    try:
        assert bootstrap_fresh_dev_db_if_empty(eng_empty) == "bootstrapped_empty"
    finally:
        eng_empty.dispose()

    # 2. Existing non-Alembic DB -> existing_unmanaged (init_db NOT called)
    existing_db = tmp_path / "dev_existing.db"
    eng_existing = create_db_engine(f"sqlite:///{existing_db.as_posix()}")
    try:
        with eng_existing.begin() as conn:
            conn.execute(text("CREATE TABLE documents (id VARCHAR(36) PRIMARY KEY)"))
        with patch("app.core.database.init_db") as mock_init:
            assert bootstrap_fresh_dev_db_if_empty(eng_existing) == "existing_unmanaged"
            mock_init.assert_not_called()
    finally:
        eng_existing.dispose()

    # 3. Alembic-managed DB -> alembic_managed (init_db NOT called)
    alembic_db = tmp_path / "dev_alembic.db"
    eng_alembic = create_db_engine(f"sqlite:///{alembic_db.as_posix()}")
    try:
        with eng_alembic.begin() as conn:
            conn.execute(text("CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL)"))
        with patch("app.core.database.init_db") as mock_init:
            assert bootstrap_fresh_dev_db_if_empty(eng_alembic) == "alembic_managed"
            mock_init.assert_not_called()
    finally:
        eng_alembic.dispose()


def test_masked_database_url_hides_password() -> None:
    pg_settings = Settings(database_url="postgres://nhai_user:TopSecretPass99@db.example.com:5432/nhai")
    masked = pg_settings.masked_database_url
    assert "TopSecretPass99" not in masked
    assert "nhai_user" in masked
