"""Phase D layout_metadata column on document_pages.

Revision ID: 0004_phase_d_layout_metadata
Revises: 0003_phase_c_standards_and_validation_project
Create Date: 2026-12-04
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0004_phase_d_layout_metadata"
down_revision: Union[str, Sequence[str], None] = "0003_phase_c_standards_and_validation_project"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("document_pages") as batch_op:
        batch_op.add_column(sa.Column("layout_metadata", sa.JSON(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("document_pages") as batch_op:
        batch_op.drop_column("layout_metadata")
