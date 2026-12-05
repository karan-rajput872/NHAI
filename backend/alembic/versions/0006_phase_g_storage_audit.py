"""Phase G storage_cleanup_audits and storage_quarantine_items tables.

Revision ID: 0006_phase_g_storage_audit
Revises: 0005_phase_f_authentication_rbac
Create Date: 2026-12-04
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0006_phase_g_storage_audit"
down_revision: Union[str, Sequence[str], None] = "0005_phase_f_authentication_rbac"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "storage_cleanup_audits",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("operation_id", sa.String(length=36), nullable=False),
        sa.Column("actor_user_id", sa.String(length=36), nullable=True),
        sa.Column("action", sa.String(length=32), nullable=False),
        sa.Column("target_identifier", sa.String(length=255), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=True),
        sa.Column("quarantine_filename", sa.String(length=255), nullable=True),
        sa.Column("file_size_bytes", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("error_code", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("audit_metadata", sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_storage_cleanup_audits_action", "storage_cleanup_audits", ["action"], unique=False)
    op.create_index("ix_storage_cleanup_audits_actor_user_id", "storage_cleanup_audits", ["actor_user_id"], unique=False)
    op.create_index("ix_storage_cleanup_audits_created_at", "storage_cleanup_audits", ["created_at"], unique=False)
    op.create_index("ix_storage_cleanup_audits_operation_id", "storage_cleanup_audits", ["operation_id"], unique=False)
    op.create_index("ix_storage_cleanup_audits_status", "storage_cleanup_audits", ["status"], unique=False)

    op.create_table(
        "storage_quarantine_items",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("operation_id", sa.String(length=36), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("original_relative_location", sa.String(length=64), nullable=False),
        sa.Column("quarantine_filename", sa.String(length=255), nullable=False),
        sa.Column("file_size_bytes", sa.Integer(), nullable=False),
        sa.Column("original_mtime", sa.DateTime(timezone=True), nullable=True),
        sa.Column("quarantined_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason", sa.String(length=128), nullable=False),
        sa.Column("related_document_id", sa.String(length=36), nullable=True),
        sa.Column("state", sa.String(length=32), nullable=False),
        sa.Column("restored_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("purged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("actor_user_id", sa.String(length=36), nullable=True),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("quarantine_filename"),
    )
    op.create_index("ix_quarantine_state_quarantined_at", "storage_quarantine_items", ["state", "quarantined_at"], unique=False)
    op.create_index("ix_storage_quarantine_items_actor_user_id", "storage_quarantine_items", ["actor_user_id"], unique=False)
    op.create_index("ix_storage_quarantine_items_operation_id", "storage_quarantine_items", ["operation_id"], unique=False)
    op.create_index("ix_storage_quarantine_items_quarantined_at", "storage_quarantine_items", ["quarantined_at"], unique=False)
    op.create_index("ix_storage_quarantine_items_related_document_id", "storage_quarantine_items", ["related_document_id"], unique=False)
    op.create_index("ix_storage_quarantine_items_state", "storage_quarantine_items", ["state"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_storage_quarantine_items_state", table_name="storage_quarantine_items")
    op.drop_index("ix_storage_quarantine_items_related_document_id", table_name="storage_quarantine_items")
    op.drop_index("ix_storage_quarantine_items_quarantined_at", table_name="storage_quarantine_items")
    op.drop_index("ix_storage_quarantine_items_operation_id", table_name="storage_quarantine_items")
    op.drop_index("ix_storage_quarantine_items_actor_user_id", table_name="storage_quarantine_items")
    op.drop_index("ix_quarantine_state_quarantined_at", table_name="storage_quarantine_items")
    op.drop_table("storage_quarantine_items")

    op.drop_index("ix_storage_cleanup_audits_status", table_name="storage_cleanup_audits")
    op.drop_index("ix_storage_cleanup_audits_operation_id", table_name="storage_cleanup_audits")
    op.drop_index("ix_storage_cleanup_audits_created_at", table_name="storage_cleanup_audits")
    op.drop_index("ix_storage_cleanup_audits_actor_user_id", table_name="storage_cleanup_audits")
    op.drop_index("ix_storage_cleanup_audits_action", table_name="storage_cleanup_audits")
    op.drop_table("storage_cleanup_audits")
