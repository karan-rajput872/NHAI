"""Phase I residual hardening: database-level append-only triggers on finding_review_actions.

Revision ID: 0008_phase_i_residual_hardening
Revises: 0007_phase_i_review_workflow
Create Date: 2026-12-04
"""

from typing import Sequence, Union

from alembic import op

revision: str = "0008_phase_i_residual_hardening"
down_revision: Union[str, Sequence[str], None] = "0007_phase_i_review_workflow"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "sqlite":
        op.execute(
            """
            CREATE TRIGGER IF NOT EXISTS trg_finding_review_actions_no_update
            BEFORE UPDATE ON finding_review_actions
            BEGIN
                SELECT RAISE(ABORT, 'finding_review_actions is append-only and cannot be updated.');
            END;
            """
        )
        op.execute(
            """
            CREATE TRIGGER IF NOT EXISTS trg_finding_review_actions_no_delete
            BEFORE DELETE ON finding_review_actions
            WHEN EXISTS (SELECT 1 FROM finding_reviews WHERE id = OLD.review_id)
            BEGIN
                SELECT RAISE(ABORT, 'finding_review_actions is append-only and cannot be deleted directly.');
            END;
            """
        )
    elif dialect == "postgresql":
        op.execute(
            """
            CREATE OR REPLACE FUNCTION fn_prevent_review_action_mutation()
            RETURNS trigger AS $$
            BEGIN
                IF TG_OP = 'UPDATE' THEN
                    RAISE EXCEPTION 'finding_review_actions is append-only and cannot be updated.';
                ELSIF TG_OP = 'DELETE' THEN
                    IF EXISTS (SELECT 1 FROM finding_reviews WHERE id = OLD.review_id) THEN
                        RAISE EXCEPTION 'finding_review_actions is append-only and cannot be deleted directly.';
                    END IF;
                    RETURN OLD;
                END IF;
                RETURN NEW;
            END;
            $$ LANGUAGE plpgsql;
            """
        )
        op.execute(
            """
            CREATE TRIGGER trg_finding_review_actions_immutable
            BEFORE UPDATE OR DELETE ON finding_review_actions
            FOR EACH ROW EXECUTE FUNCTION fn_prevent_review_action_mutation();
            """
        )


def downgrade() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "sqlite":
        op.execute("DROP TRIGGER IF EXISTS trg_finding_review_actions_no_delete;")
        op.execute("DROP TRIGGER IF EXISTS trg_finding_review_actions_no_update;")
    elif dialect == "postgresql":
        op.execute("DROP TRIGGER IF EXISTS trg_finding_review_actions_immutable ON finding_review_actions;")
        op.execute("DROP FUNCTION IF EXISTS fn_prevent_review_action_mutation();")
