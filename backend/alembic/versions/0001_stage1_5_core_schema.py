"""Stage 1-5 core schema (documents, pages, tables, entities, validations, observations).

Revision ID: 0001_stage1_5_core_schema
Revises:
Create Date: 2026-12-04
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001_stage1_5_core_schema"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "documents",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("storage_filename", sa.String(length=255), nullable=False),
        sa.Column("document_type", sa.String(length=32), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False),
        sa.Column("mime_type", sa.String(length=128), nullable=False),
        sa.Column("page_count", sa.Integer(), nullable=False),
        sa.Column("total_characters", sa.Integer(), nullable=False),
        sa.Column("table_count", sa.Integer(), nullable=False),
        sa.Column("warning_count", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("extraction_method", sa.String(length=64), nullable=False),
        sa.Column("extraction_summary", sa.JSON(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("storage_filename"),
    )
    op.create_index("ix_documents_document_type", "documents", ["document_type"], unique=False)
    op.create_index("ix_documents_original_filename", "documents", ["original_filename"], unique=False)
    op.create_index("ix_documents_status", "documents", ["status"], unique=False)
    op.create_index("ix_documents_uploaded_at", "documents", ["uploaded_at"], unique=False)

    op.create_table(
        "document_pages",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("document_id", sa.String(length=36), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("extracted_text", sa.Text(), nullable=False),
        sa.Column("char_count", sa.Integer(), nullable=False),
        sa.Column("is_empty_text", sa.Boolean(), nullable=False),
        sa.Column("needs_ocr", sa.Boolean(), nullable=False),
        sa.Column("extraction_status", sa.String(length=32), nullable=False),
        sa.Column("extraction_method", sa.String(length=64), nullable=False),
        sa.Column("extracted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("document_id", "page_number", name="uq_document_pages_doc_page"),
    )
    op.create_index("ix_document_pages_doc_page", "document_pages", ["document_id", "page_number"], unique=False)
    op.create_index("ix_document_pages_document_id", "document_pages", ["document_id"], unique=False)

    op.create_table(
        "document_tables",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("document_id", sa.String(length=36), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("table_index", sa.Integer(), nullable=False),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("column_count", sa.Integer(), nullable=False),
        sa.Column("table_data", sa.JSON(), nullable=False),
        sa.Column("extraction_status", sa.String(length=32), nullable=False),
        sa.Column("extraction_method", sa.String(length=64), nullable=False),
        sa.Column("extracted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("document_id", "page_number", "table_index", name="uq_document_tables_doc_page_idx"),
    )
    op.create_index("ix_document_tables_doc_page", "document_tables", ["document_id", "page_number"], unique=False)
    op.create_index("ix_document_tables_document_id", "document_tables", ["document_id"], unique=False)

    op.create_table(
        "extracted_entities",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("document_id", sa.String(length=36), nullable=False),
        sa.Column("entity_type", sa.String(length=48), nullable=False),
        sa.Column("entity_subtype", sa.String(length=64), nullable=True),
        sa.Column("field_name", sa.String(length=128), nullable=False),
        sa.Column("raw_value", sa.Text(), nullable=False),
        sa.Column("normalized_value", sa.Text(), nullable=True),
        sa.Column("normalized_unit", sa.String(length=48), nullable=True),
        sa.Column("attributes", sa.JSON(), nullable=True),
        sa.Column("page_number", sa.Integer(), nullable=True),
        sa.Column("source_table_id", sa.String(length=36), nullable=True),
        sa.Column("source_row_index", sa.Integer(), nullable=True),
        sa.Column("source_text", sa.Text(), nullable=False),
        sa.Column("extraction_method", sa.String(length=64), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("extraction_status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_table_id"], ["document_tables.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_extracted_entities_doc_page", "extracted_entities", ["document_id", "page_number"], unique=False)
    op.create_index("ix_extracted_entities_doc_type", "extracted_entities", ["document_id", "entity_type"], unique=False)
    op.create_index("ix_extracted_entities_document_id", "extracted_entities", ["document_id"], unique=False)
    op.create_index("ix_extracted_entities_entity_subtype", "extracted_entities", ["entity_subtype"], unique=False)
    op.create_index("ix_extracted_entities_entity_type", "extracted_entities", ["entity_type"], unique=False)
    op.create_index("ix_extracted_entities_field_name", "extracted_entities", ["field_name"], unique=False)
    op.create_index("ix_extracted_entities_page_number", "extracted_entities", ["page_number"], unique=False)
    op.create_index("ix_extracted_entities_source_table_id", "extracted_entities", ["source_table_id"], unique=False)

    op.create_table(
        "validation_results",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("document_id", sa.String(length=36), nullable=False),
        sa.Column("rule_id", sa.String(length=64), nullable=False),
        sa.Column("rule_name", sa.String(length=160), nullable=False),
        sa.Column("validation_category", sa.String(length=48), nullable=False),
        sa.Column("validation_status", sa.String(length=32), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("expected_value", sa.Text(), nullable=True),
        sa.Column("observed_value", sa.Text(), nullable=True),
        sa.Column("difference", sa.Text(), nullable=True),
        sa.Column("tolerance", sa.String(length=64), nullable=True),
        sa.Column("source_entity_ids", sa.JSON(), nullable=False),
        sa.Column("source_references", sa.JSON(), nullable=False),
        sa.Column("rule_version", sa.String(length=32), nullable=False),
        sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attributes", sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_validation_results_doc_cat", "validation_results", ["document_id", "validation_category"], unique=False)
    op.create_index("ix_validation_results_doc_rule", "validation_results", ["document_id", "rule_id"], unique=False)
    op.create_index("ix_validation_results_doc_status", "validation_results", ["document_id", "validation_status"], unique=False)
    op.create_index("ix_validation_results_document_id", "validation_results", ["document_id"], unique=False)
    op.create_index("ix_validation_results_rule_id", "validation_results", ["rule_id"], unique=False)
    op.create_index("ix_validation_results_validation_category", "validation_results", ["validation_category"], unique=False)
    op.create_index("ix_validation_results_validation_status", "validation_results", ["validation_status"], unique=False)

    op.create_table(
        "review_observations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("document_id", sa.String(length=36), nullable=False),
        sa.Column("validation_result_id", sa.String(length=36), nullable=True),
        sa.Column("observation_code", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("observation_category", sa.String(length=48), nullable=False),
        sa.Column("severity", sa.String(length=24), nullable=False),
        sa.Column("observation_status", sa.String(length=32), nullable=False),
        sa.Column("suggested_action", sa.Text(), nullable=False),
        sa.Column("technical_basis", sa.Text(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("rule_id", sa.String(length=64), nullable=False),
        sa.Column("rule_version", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewer_comment", sa.Text(), nullable=True),
        sa.Column("resolution_note", sa.Text(), nullable=True),
        sa.Column("attributes", sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["validation_result_id"], ["validation_results.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_obs_doc_cat", "review_observations", ["document_id", "observation_category"], unique=False)
    op.create_index("ix_obs_doc_severity", "review_observations", ["document_id", "severity"], unique=False)
    op.create_index("ix_obs_doc_status", "review_observations", ["document_id", "observation_status"], unique=False)
    op.create_index("ix_review_observations_document_id", "review_observations", ["document_id"], unique=False)
    op.create_index("ix_review_observations_observation_category", "review_observations", ["observation_category"], unique=False)
    op.create_index("ix_review_observations_observation_code", "review_observations", ["observation_code"], unique=False)
    op.create_index("ix_review_observations_observation_status", "review_observations", ["observation_status"], unique=False)
    op.create_index("ix_review_observations_rule_id", "review_observations", ["rule_id"], unique=False)
    op.create_index("ix_review_observations_severity", "review_observations", ["severity"], unique=False)
    op.create_index("ix_review_observations_validation_result_id", "review_observations", ["validation_result_id"], unique=False)

    op.create_table(
        "observation_evidences",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("observation_id", sa.String(length=36), nullable=False),
        sa.Column("validation_result_id", sa.String(length=36), nullable=True),
        sa.Column("source_entity_id", sa.String(length=36), nullable=True),
        sa.Column("document_id", sa.String(length=36), nullable=False),
        sa.Column("document_name", sa.String(length=255), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=True),
        sa.Column("source_table_id", sa.String(length=36), nullable=True),
        sa.Column("source_row_index", sa.Integer(), nullable=True),
        sa.Column("evidence_type", sa.String(length=48), nullable=False),
        sa.Column("field_name", sa.String(length=128), nullable=False),
        sa.Column("raw_value", sa.Text(), nullable=False),
        sa.Column("normalized_value", sa.Text(), nullable=True),
        sa.Column("normalized_unit", sa.String(length=48), nullable=True),
        sa.Column("source_text", sa.Text(), nullable=False),
        sa.Column("extraction_method", sa.String(length=64), nullable=False),
        sa.Column("extraction_confidence", sa.Float(), nullable=False),
        sa.Column("evidence_role", sa.String(length=32), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["observation_id"], ["review_observations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_entity_id"], ["extracted_entities.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["source_table_id"], ["document_tables.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["validation_result_id"], ["validation_results.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_observation_evidences_document_id", "observation_evidences", ["document_id"], unique=False)
    op.create_index("ix_observation_evidences_observation_id", "observation_evidences", ["observation_id"], unique=False)
    op.create_index("ix_observation_evidences_source_entity_id", "observation_evidences", ["source_entity_id"], unique=False)
    op.create_index("ix_observation_evidences_validation_result_id", "observation_evidences", ["validation_result_id"], unique=False)


def downgrade() -> None:
    op.drop_table("observation_evidences")
    op.drop_table("review_observations")
    op.drop_table("validation_results")
    op.drop_table("extracted_entities")
    op.drop_table("document_tables")
    op.drop_table("document_pages")
    op.drop_table("documents")
