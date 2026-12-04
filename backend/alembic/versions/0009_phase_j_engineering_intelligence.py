"""Phase J engineering intelligence, risk register, assessments, correlations, trends, and explanations.

Revision ID: 0009_phase_j_engineering_intelligence
Revises: 0008_phase_i_residual_hardening
Create Date: 2026-12-04
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0009_phase_j_engineering_intelligence"
down_revision: Union[str, Sequence[str], None] = "0008_phase_i_residual_hardening"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "project_risks",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("finding_review_id", sa.String(length=36), nullable=True),
        sa.Column("validation_result_id", sa.String(length=36), nullable=True),
        sa.Column("primary_document_id", sa.String(length=36), nullable=True),
        sa.Column("risk_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=240), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("risk_category", sa.String(length=48), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("system_score", sa.Float(), nullable=True),
        sa.Column("system_priority", sa.String(length=24), nullable=False),
        sa.Column("human_priority_override", sa.String(length=24), nullable=True),
        sa.Column("effective_priority", sa.String(length=24), nullable=False),
        sa.Column("risk_model_version", sa.String(length=32), nullable=False),
        sa.Column("evidence_confidence", sa.Float(), nullable=True),
        sa.Column("assigned_to_user_id", sa.String(length=36), nullable=True),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("target_due_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("mitigation_notes", sa.Text(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("source_finding_ids", sa.JSON(), nullable=False),
        sa.Column("source_document_ids", sa.JSON(), nullable=False),
        sa.Column("source_references", sa.JSON(), nullable=False),
        sa.Column("first_detected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_detected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_assessed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["assigned_to_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["finding_review_id"], ["finding_reviews.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["primary_document_id"], ["documents.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["validation_result_id"], ["validation_results.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "risk_fingerprint", name="uq_project_risks_project_fingerprint"),
    )
    for col in (
        "assigned_to_user_id",
        "effective_priority",
        "finding_review_id",
        "primary_document_id",
        "project_id",
        "risk_category",
        "risk_fingerprint",
        "status",
        "system_priority",
        "validation_result_id",
    ):
        op.create_index(f"ix_project_risks_{col}", "project_risks", [col], unique=False)
    op.create_index("ix_project_risks_project_status", "project_risks", ["project_id", "status"], unique=False)
    op.create_index("ix_project_risks_project_priority", "project_risks", ["project_id", "effective_priority"], unique=False)
    op.create_index("ix_project_risks_project_category", "project_risks", ["project_id", "risk_category"], unique=False)

    op.create_table(
        "risk_assessments",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("risk_id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("risk_model_version", sa.String(length=32), nullable=False),
        sa.Column("risk_score", sa.Float(), nullable=True),
        sa.Column("risk_level", sa.String(length=24), nullable=False),
        sa.Column("severity_score", sa.Float(), nullable=True),
        sa.Column("impact_score", sa.Float(), nullable=True),
        sa.Column("recurrence_count", sa.Integer(), nullable=False),
        sa.Column("confidence_score", sa.Float(), nullable=True),
        sa.Column("scope_count", sa.Integer(), nullable=False),
        sa.Column("review_state_at_assessment", sa.String(length=32), nullable=True),
        sa.Column("human_override_at_assessment", sa.String(length=24), nullable=True),
        sa.Column("calculation_explanation", sa.JSON(), nullable=False),
        sa.Column("source_finding_ids", sa.JSON(), nullable=False),
        sa.Column("source_document_ids", sa.JSON(), nullable=False),
        sa.Column("assessed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["risk_id"], ["project_risks.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_risk_assessments_assessed_at", "risk_assessments", ["assessed_at"], unique=False)
    op.create_index("ix_risk_assessments_project_id", "risk_assessments", ["project_id"], unique=False)
    op.create_index("ix_risk_assessments_risk_id", "risk_assessments", ["risk_id"], unique=False)

    op.create_table(
        "risk_actions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("risk_id", sa.String(length=36), nullable=False),
        sa.Column("actor_user_id", sa.String(length=36), nullable=True),
        sa.Column("action_type", sa.String(length=32), nullable=False),
        sa.Column("previous_status", sa.String(length=32), nullable=True),
        sa.Column("new_status", sa.String(length=32), nullable=False),
        sa.Column("previous_priority", sa.String(length=24), nullable=True),
        sa.Column("new_priority", sa.String(length=24), nullable=True),
        sa.Column("previous_assignee_id", sa.String(length=36), nullable=True),
        sa.Column("new_assignee_id", sa.String(length=36), nullable=True),
        sa.Column("justification", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["new_assignee_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["previous_assignee_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["risk_id"], ["project_risks.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_risk_actions_action_type", "risk_actions", ["action_type"], unique=False)
    op.create_index("ix_risk_actions_actor_user_id", "risk_actions", ["actor_user_id"], unique=False)
    op.create_index("ix_risk_actions_created_at", "risk_actions", ["created_at"], unique=False)
    op.create_index("ix_risk_actions_risk_id", "risk_actions", ["risk_id"], unique=False)

    op.create_table(
        "risk_correlation_groups",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("correlation_key", sa.String(length=128), nullable=False),
        sa.Column("match_classification", sa.String(length=32), nullable=False),
        sa.Column("algorithm_version", sa.String(length=32), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("matching_dimensions", sa.JSON(), nullable=False),
        sa.Column("matching_rationale", sa.Text(), nullable=False),
        sa.Column("related_risk_ids", sa.JSON(), nullable=False),
        sa.Column("related_finding_ids", sa.JSON(), nullable=False),
        sa.Column("source_document_ids", sa.JSON(), nullable=False),
        sa.Column("first_observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_risk_correlation_groups_correlation_key", "risk_correlation_groups", ["correlation_key"], unique=False)
    op.create_index("ix_risk_correlation_groups_match_classification", "risk_correlation_groups", ["match_classification"], unique=False)
    op.create_index("ix_risk_correlation_groups_project_id", "risk_correlation_groups", ["project_id"], unique=False)

    op.create_table(
        "risk_trend_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("risk_id", sa.String(length=36), nullable=True),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("risk_model_version", sa.String(length=32), nullable=False),
        sa.Column("previous_level", sa.String(length=24), nullable=True),
        sa.Column("new_level", sa.String(length=24), nullable=True),
        sa.Column("previous_score", sa.Float(), nullable=True),
        sa.Column("new_score", sa.Float(), nullable=True),
        sa.Column("details", sa.JSON(), nullable=True),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["risk_id"], ["project_risks.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_risk_trend_events_event_type", "risk_trend_events", ["event_type"], unique=False)
    op.create_index("ix_risk_trend_events_project_id", "risk_trend_events", ["project_id"], unique=False)
    op.create_index("ix_risk_trend_events_recorded_at", "risk_trend_events", ["recorded_at"], unique=False)
    op.create_index("ix_risk_trend_events_risk_id", "risk_trend_events", ["risk_id"], unique=False)

    op.create_table(
        "risk_explanations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("risk_id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("is_ai_generated", sa.Boolean(), nullable=False),
        sa.Column("approval_status", sa.String(length=24), nullable=False),
        sa.Column("explanation_text", sa.Text(), nullable=False),
        sa.Column("structured_context", sa.JSON(), nullable=False),
        sa.Column("created_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("approved_by_user_id", sa.String(length=36), nullable=True),
        sa.Column("approval_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["approved_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["risk_id"], ["project_risks.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_risk_explanations_approval_status", "risk_explanations", ["approval_status"], unique=False)
    op.create_index("ix_risk_explanations_project_id", "risk_explanations", ["project_id"], unique=False)
    op.create_index("ix_risk_explanations_risk_id", "risk_explanations", ["risk_id"], unique=False)

    dialect = op.get_bind().dialect.name
    if dialect == "sqlite":
        op.execute(
            """
            CREATE TRIGGER IF NOT EXISTS trg_risk_assessments_no_update
            BEFORE UPDATE ON risk_assessments
            BEGIN
                SELECT RAISE(ABORT, 'risk_assessments is append-only and cannot be updated.');
            END;
            """
        )
        op.execute(
            """
            CREATE TRIGGER IF NOT EXISTS trg_risk_assessments_no_delete
            BEFORE DELETE ON risk_assessments
            WHEN EXISTS (SELECT 1 FROM project_risks WHERE id = OLD.risk_id)
            BEGIN
                SELECT RAISE(ABORT, 'risk_assessments is append-only and cannot be deleted directly.');
            END;
            """
        )
        op.execute(
            """
            CREATE TRIGGER IF NOT EXISTS trg_risk_actions_no_update
            BEFORE UPDATE ON risk_actions
            BEGIN
                SELECT RAISE(ABORT, 'risk_actions is append-only and cannot be updated.');
            END;
            """
        )
        op.execute(
            """
            CREATE TRIGGER IF NOT EXISTS trg_risk_actions_no_delete
            BEFORE DELETE ON risk_actions
            WHEN EXISTS (SELECT 1 FROM project_risks WHERE id = OLD.risk_id)
            BEGIN
                SELECT RAISE(ABORT, 'risk_actions is append-only and cannot be deleted directly.');
            END;
            """
        )
        op.execute(
            """
            CREATE TRIGGER IF NOT EXISTS trg_risk_trend_events_no_update
            BEFORE UPDATE ON risk_trend_events
            BEGIN
                SELECT RAISE(ABORT, 'risk_trend_events is append-only and cannot be updated.');
            END;
            """
        )
        op.execute(
            """
            CREATE TRIGGER IF NOT EXISTS trg_risk_trend_events_no_delete
            BEFORE DELETE ON risk_trend_events
            WHEN EXISTS (SELECT 1 FROM projects WHERE id = OLD.project_id)
            BEGIN
                SELECT RAISE(ABORT, 'risk_trend_events is append-only and cannot be deleted directly.');
            END;
            """
        )


def downgrade() -> None:
    if op.get_bind().dialect.name == "sqlite":
        for trg in (
            "trg_risk_trend_events_no_delete",
            "trg_risk_trend_events_no_update",
            "trg_risk_actions_no_delete",
            "trg_risk_actions_no_update",
            "trg_risk_assessments_no_delete",
            "trg_risk_assessments_no_update",
        ):
            op.execute(f"DROP TRIGGER IF EXISTS {trg}")
    op.drop_table("risk_explanations")
    op.drop_table("risk_trend_events")
    op.drop_table("risk_correlation_groups")
    op.drop_table("risk_actions")
    op.drop_table("risk_assessments")
    op.drop_table("project_risks")
