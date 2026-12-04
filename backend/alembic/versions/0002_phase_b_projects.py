"""Phase B project grouping and document-project association.

Revision ID: 0002_phase_b_projects
Revises: 0001_stage1_5_core_schema
Create Date: 2026-12-04
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_phase_b_projects"
down_revision: Union[str, Sequence[str], None] = "0001_stage1_5_core_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "projects",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("location", sa.String(length=200), nullable=True),
        sa.Column("highway_number", sa.String(length=64), nullable=True),
        sa.Column("project_metadata", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_projects_created_at", "projects", ["created_at"], unique=False)
    op.create_index("ix_projects_highway_number", "projects", ["highway_number"], unique=False)
    op.create_index("ix_projects_name", "projects", ["name"], unique=False)

    with op.batch_alter_table("documents") as batch_op:
        batch_op.add_column(sa.Column("project_id", sa.String(length=36), nullable=True))
        batch_op.create_foreign_key(
            "fk_documents_project_id_projects",
            "projects",
            ["project_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index("ix_documents_project_id", ["project_id"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("documents") as batch_op:
        batch_op.drop_index("ix_documents_project_id")
        batch_op.drop_constraint("fk_documents_project_id_projects", type_="foreignkey")
        batch_op.drop_column("project_id")

    op.drop_index("ix_projects_name", table_name="projects")
    op.drop_index("ix_projects_highway_number", table_name="projects")
    op.drop_index("ix_projects_created_at", table_name="projects")
    op.drop_table("projects")
