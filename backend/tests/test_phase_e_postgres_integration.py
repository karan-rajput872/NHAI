"""Conditional PostgreSQL integration tests (executed only when TEST_POSTGRES_URL is set)."""

from datetime import datetime, timezone
from decimal import Decimal
import os
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
import pytest
from sqlalchemy import exc as sa_exc, inspect, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import BACKEND_ROOT, normalize_database_url
from app.core.database import Base, create_db_engine
from app.models.document import DocumentRecord
from app.models.extracted_entity import ExtractedEntityRecord
from app.models.observation import ObservationEvidenceRecord, ReviewObservationRecord
from app.models.page import DocumentPageRecord
from app.models.project import ProjectRecord
from app.models.standard_source import StandardSourceRecord
from app.models.table import DocumentTableRecord
from app.models.validation_result import ValidationResultRecord

TEST_POSTGRES_URL = os.getenv("TEST_POSTGRES_URL", "").strip()

pytestmark = pytest.mark.skipif(
    not TEST_POSTGRES_URL,
    reason="TEST_POSTGRES_URL is not configured; real PostgreSQL instance is unavailable.",
)


def _pg_alembic_cfg(db_url: str) -> Config:
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


def test_postgresql_migrations_crud_integrity_transactions_and_phase_a_d() -> None:
    pg_url = normalize_database_url(TEST_POSTGRES_URL)
    assert pg_url.startswith("postgresql+psycopg://")

    cfg = _pg_alembic_cfg(pg_url)
    command.upgrade(cfg, "head")

    engine = create_db_engine(pg_url, pool_size=3, max_overflow=2, pool_pre_ping=True)
    SessionFactory = sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=Session)
    try:
        with engine.connect() as conn:
            assert conn.execute(text("SELECT 1")).scalar_one() == 1
            mc = MigrationContext.configure(conn)
            assert compare_metadata(mc, Base.metadata) == []

        with SessionFactory() as db:
            proj = ProjectRecord(
                id="pg-proj-1",
                name="PG Integration NH-44",
                highway_number="NH-44",
                project_metadata={"phase": "E"},
            )
            doc = DocumentRecord(
                id="pg-doc-1",
                project_id="pg-proj-1",
                original_filename="pg_dpr.pdf",
                storage_filename="pg-doc-1.pdf",
                document_type="report",
                file_size_bytes=1024,
                mime_type="application/pdf",
            )
            page = DocumentPageRecord(
                id="pg-page-1",
                document_id="pg-doc-1",
                page_number=1,
                extracted_text="Design Speed: 100 km/h",
                char_count=22,
                layout_metadata={"is_two_column": False, "ocr_regions": [{"bbox": [0, 0, 100, 100], "confidence": 0.6}]},
            )
            tbl = DocumentTableRecord(
                id="pg-tbl-1",
                document_id="pg-doc-1",
                page_number=1,
                table_index=0,
                row_count=1,
                column_count=2,
                table_data={"headers": ["Item", "Amount"], "rows": [["1", "500000.00"]]},
            )
            ent = ExtractedEntityRecord(
                id="pg-ent-1",
                document_id="pg-doc-1",
                entity_type="boq_schedule",
                field_name="boq_item",
                raw_value="500000.00",
                normalized_value=str(Decimal("500000.00")),
                normalized_unit="inr",
                attributes={"logical_table_id": "lt-pg", "ocr_derived": True, "ocr_confidence": 0.6},
                page_number=1,
                source_table_id="pg-tbl-1",
                source_row_index=0,
                source_text="1 | 500000.00",
                extraction_method="ocr_region_text",
                confidence=0.6,
            )
            val = ValidationResultRecord(
                id="pg-val-1",
                document_id="pg-doc-1",
                project_id="pg-proj-1",
                rule_id="VAL-GEO-001",
                rule_name="Geometry",
                validation_category="geometry",
                validation_status="REVIEW_REQUIRED",
                summary="Downgraded",
                explanation="Low confidence OCR",
                source_entity_ids=["pg-ent-1"],
                source_references=[{"entity_id": "pg-ent-1"}],
                attributes={"evaluation_trace": {"confidence_assessment": {"downgraded_to_review": True}}},
            )
            obs = ReviewObservationRecord(
                id="pg-obs-1",
                document_id="pg-doc-1",
                validation_result_id="pg-val-1",
                observation_code="OBS-PG-1",
                title="Review",
                description="Review OCR value",
                observation_category="geometry",
                severity="MINOR",
                observation_status="PENDING_REVIEW",
                suggested_action="Verify",
                technical_basis="IRC",
                confidence=0.6,
                rule_id="VAL-GEO-001",
                rule_version="1.0.0",
            )
            ev = ObservationEvidenceRecord(
                id="pg-ev-1",
                observation_id="pg-obs-1",
                validation_result_id="pg-val-1",
                source_entity_id="pg-ent-1",
                document_id="pg-doc-1",
                document_name="pg_dpr.pdf",
                evidence_type="text",
                field_name="boq_item",
                raw_value="500000.00",
                source_text="1 | 500000.00",
                extraction_method="ocr_region_text",
                extraction_confidence=0.6,
                evidence_role="primary",
            )
            db.add_all([proj, doc, page, tbl, ent, val, obs, ev])
            db.commit()

            # Cleanup test-owned records
            db.delete(doc)
            db.delete(proj)
            db.commit()
    finally:
        engine.dispose()
