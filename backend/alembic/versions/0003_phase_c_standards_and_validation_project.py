"""Phase C standards register and validation_results.project_id association.

Revision ID: 0003_phase_c_standards_and_validation_project
Revises: 0002_phase_b_projects
Create Date: 2026-12-04
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_phase_c_standards_and_validation_project"
down_revision: Union[str, Sequence[str], None] = "0002_phase_b_projects"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "standards_sources",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("source_code", sa.String(length=128), nullable=False),
        sa.Column("authority", sa.String(length=64), nullable=False),
        sa.Column("document_title", sa.String(length=300), nullable=False),
        sa.Column("document_code", sa.String(length=128), nullable=False),
        sa.Column("edition", sa.String(length=64), nullable=True),
        sa.Column("revision", sa.String(length=64), nullable=True),
        sa.Column("publication_year", sa.Integer(), nullable=True),
        sa.Column("clause_reference", sa.String(length=128), nullable=True),
        sa.Column("page_reference", sa.String(length=64), nullable=True),
        sa.Column("requirement_summary", sa.Text(), nullable=False),
        sa.Column("source_uri", sa.String(length=500), nullable=True),
        sa.Column("source_sha256", sa.String(length=64), nullable=True),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.Column("applicability_conditions", sa.JSON(), nullable=True),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=True),
        sa.Column("effective_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verified_by", sa.String(length=128), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verification_notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_standards_code_edition", "standards_sources", ["document_code", "edition"], unique=False)
    op.create_index("ix_standards_sources_authority", "standards_sources", ["authority"], unique=False)
    op.create_index("ix_standards_sources_document_code", "standards_sources", ["document_code"], unique=False)
    op.create_index("ix_standards_sources_publication_year", "standards_sources", ["publication_year"], unique=False)
    op.create_index("ix_standards_sources_source_code", "standards_sources", ["source_code"], unique=True)
    op.create_index("ix_standards_sources_verification_status", "standards_sources", ["verification_status"], unique=False)

    with op.batch_alter_table("validation_results") as batch_op:
        batch_op.add_column(sa.Column("project_id", sa.String(length=36), nullable=True))
        batch_op.create_foreign_key(
            "fk_validation_results_project_id_projects",
            "projects",
            ["project_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index("ix_validation_results_project_id", ["project_id"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("validation_results") as batch_op:
        batch_op.drop_index("ix_validation_results_project_id")
        batch_op.drop_constraint("fk_validation_results_project_id_projects", type_="foreignkey")
        batch_op.drop_column("project_id")

    op.drop_index("ix_standards_sources_verification_status", table_name="standards_sources")
    op.drop_index("ix_standards_sources_source_code", table_name="standards_sources")
    op.drop_index("ix_standards_sources_publication_year", table_name="standards_sources")
    op.drop_index("ix_standards_sources_document_code", table_name="standards_sources")
    op.drop_index("ix_standards_sources_authority", table_name="standards_sources")
    op.drop_index("ix_standards_code_edition", table_name="standards_sources")
    op.drop_table("standards_sources")
