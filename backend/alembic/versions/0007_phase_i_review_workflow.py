"""Phase I finding_reviews and finding_review_actions tables.

Revision ID: 0007_phase_i_review_workflow
Revises: 0006_phase_g_storage_audit
Create Date: 2026-12-04
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0007_phase_i_review_workflow"
down_revision: Union[str, Sequence[str], None] = "0006_phase_g_storage_audit"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "finding_reviews",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("primary_document_id", sa.String(length=36), nullable=True),
        sa.Column("validation_result_id", sa.String(length=36), nullable=True),
        sa.Column("finding_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("rule_id", sa.String(length=64), nullable=False),
        sa.Column("rule_version", sa.String(length=32), nullable=False),
        sa.Column("validation_category", sa.String(length=48), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("latest_decision", sa.String(length=32), nullable=True),
        sa.Column("assigned_to_user_id", sa.String(length=36), nullable=True),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("target_due_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finding_snapshot", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["assigned_to_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["primary_document_id"], ["documents.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["validation_result_id"], ["validation_results.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "finding_fingerprint", name="uq_finding_reviews_project_fingerprint"),
    )
    op.create_index("ix_finding_reviews_assigned_to_user_id", "finding_reviews", ["assigned_to_user_id"], unique=False)
    op.create_index("ix_finding_reviews_assignee_status", "finding_reviews", ["assigned_to_user_id", "status"], unique=False)
    op.create_index("ix_finding_reviews_finding_fingerprint", "finding_reviews", ["finding_fingerprint"], unique=False)
    op.create_index("ix_finding_reviews_primary_document_id", "finding_reviews", ["primary_document_id"], unique=False)
    op.create_index("ix_finding_reviews_project_category", "finding_reviews", ["project_id", "validation_category"], unique=False)
    op.create_index("ix_finding_reviews_project_id", "finding_reviews", ["project_id"], unique=False)
    op.create_index("ix_finding_reviews_project_status", "finding_reviews", ["project_id", "status"], unique=False)
    op.create_index("ix_finding_reviews_rule_id", "finding_reviews", ["rule_id"], unique=False)
    op.create_index("ix_finding_reviews_status", "finding_reviews", ["status"], unique=False)
    op.create_index("ix_finding_reviews_validation_category", "finding_reviews", ["validation_category"], unique=False)
    op.create_index("ix_finding_reviews_validation_result_id", "finding_reviews", ["validation_result_id"], unique=False)

    op.create_table(
        "finding_review_actions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("review_id", sa.String(length=36), nullable=False),
        sa.Column("actor_user_id", sa.String(length=36), nullable=True),
        sa.Column("action_type", sa.String(length=32), nullable=False),
        sa.Column("previous_status", sa.String(length=32), nullable=True),
        sa.Column("new_status", sa.String(length=32), nullable=False),
        sa.Column("decision", sa.String(length=32), nullable=True),
        sa.Column("justification", sa.Text(), nullable=True),
        sa.Column("previous_assignee_id", sa.String(length=36), nullable=True),
        sa.Column("new_assignee_id", sa.String(length=36), nullable=True),
        sa.Column("evidence_references", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["new_assignee_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["previous_assignee_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["review_id"], ["finding_reviews.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_finding_review_actions_action_type", "finding_review_actions", ["action_type"], unique=False)
    op.create_index("ix_finding_review_actions_actor_user_id", "finding_review_actions", ["actor_user_id"], unique=False)
    op.create_index("ix_finding_review_actions_created_at", "finding_review_actions", ["created_at"], unique=False)
    op.create_index("ix_finding_review_actions_review_id", "finding_review_actions", ["review_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_finding_review_actions_review_id", table_name="finding_review_actions")
    op.drop_index("ix_finding_review_actions_created_at", table_name="finding_review_actions")
    op.drop_index("ix_finding_review_actions_actor_user_id", table_name="finding_review_actions")
    op.drop_index("ix_finding_review_actions_action_type", table_name="finding_review_actions")
    op.drop_table("finding_review_actions")

    op.drop_index("ix_finding_reviews_validation_result_id", table_name="finding_reviews")
    op.drop_index("ix_finding_reviews_validation_category", table_name="finding_reviews")
    op.drop_index("ix_finding_reviews_status", table_name="finding_reviews")
    op.drop_index("ix_finding_reviews_rule_id", table_name="finding_reviews")
    op.drop_index("ix_finding_reviews_project_status", table_name="finding_reviews")
    op.drop_index("ix_finding_reviews_project_id", table_name="finding_reviews")
    op.drop_index("ix_finding_reviews_project_category", table_name="finding_reviews")
    op.drop_index("ix_finding_reviews_primary_document_id", table_name="finding_reviews")
    op.drop_index("ix_finding_reviews_finding_fingerprint", table_name="finding_reviews")
    op.drop_index("ix_finding_reviews_assignee_status", table_name="finding_reviews")
    op.drop_index("ix_finding_reviews_assigned_to_user_id", table_name="finding_reviews")
    op.drop_table("finding_reviews")
