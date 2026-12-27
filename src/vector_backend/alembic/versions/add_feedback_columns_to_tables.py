"""move feedback into messages and tool_calls

Revision ID: c6d7e8f9a0b1
Revises: b1f2e3d4c5a6
Create Date: 2026-12-26

The downgrade restores every rating value, but not the original feedback row
IDs or rating timestamps: the inline columns do not store them.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "c6d7e8f9a0b1"
down_revision = "b1f2e3d4c5a6"
branch_labels = None
depends_on = None

# Raised inside the migration transaction, so a mismatch rolls everything back.
# Written in PL/pgSQL so that it is also part of offline (--sql) output.
VERIFY_RATINGS = """
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM feedback f
        LEFT JOIN messages m ON m.id = f.message_id
        LEFT JOIN tool_calls t ON t.id = f.tool_call_id
        WHERE COALESCE(m.feedback, t.feedback) IS DISTINCT FROM f.feedback_value
    ) OR (SELECT count(*) FROM feedback) <> (
        (SELECT count(*) FROM messages WHERE feedback IS NOT NULL)
        + (SELECT count(*) FROM tool_calls WHERE feedback IS NOT NULL)
    ) THEN
        RAISE EXCEPTION 'feedback migration did not preserve all ratings';
    END IF;
END
$$
"""


def upgrade() -> None:
    """Copy all ratings into feedback columns, verify them, and drop the feedback table."""
    op.add_column("messages", sa.Column("feedback", sa.Integer(), nullable=True))
    op.create_check_constraint("messages_feedback_check", "messages", "feedback IN (1, -1)")
    op.add_column("tool_calls", sa.Column("feedback", sa.Integer(), nullable=True))
    op.create_check_constraint("tool_calls_feedback_check", "tool_calls", "feedback IN (1, -1)")

    op.execute("UPDATE messages m SET feedback = f.feedback_value "
               "FROM feedback f WHERE f.message_id = m.id")
    op.execute("UPDATE tool_calls t SET feedback = f.feedback_value "
               "FROM feedback f WHERE f.tool_call_id = t.id")
    op.execute(VERIFY_RATINGS)
    op.drop_table("feedback")


def downgrade() -> None:
    """Recreate the feedback table from the columns, verify it, and drop the columns."""
    # Spelled out here rather than imported: a migration should not change
    # because another revision's helper did.
    op.create_table(
        "feedback",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("message_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("messages.id", ondelete="CASCADE"), nullable=True),
        sa.Column("tool_call_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("tool_calls.id", ondelete="CASCADE"), nullable=True),
        sa.Column("feedback_value", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("feedback_value IN (1, -1)", name="feedback_value_check"),
        sa.CheckConstraint("(message_id IS NULL) <> (tool_call_id IS NULL)",
                           name="feedback_target_check"),
        sa.UniqueConstraint("message_id", name="unique_message_feedback"),
        sa.UniqueConstraint("tool_call_id", name="unique_tool_call_feedback"),
    )
    op.execute("INSERT INTO feedback (message_id, feedback_value) "
               "SELECT id, feedback FROM messages WHERE feedback IS NOT NULL")
    op.execute("INSERT INTO feedback (tool_call_id, feedback_value) "
               "SELECT id, feedback FROM tool_calls WHERE feedback IS NOT NULL")
    op.execute(VERIFY_RATINGS)

    op.drop_constraint("tool_calls_feedback_check", "tool_calls", type_="check")
    op.drop_column("tool_calls", "feedback")
    op.drop_constraint("messages_feedback_check", "messages", type_="check")
    op.drop_column("messages", "feedback")
