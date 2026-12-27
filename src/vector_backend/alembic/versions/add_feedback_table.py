"""add feedback table

Revision ID: b1f2e3d4c5a6
Revises: ac8bbbe6d3cc
Create Date: 2026-12-26
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "b1f2e3d4c5a6"
down_revision = "ac8bbbe6d3cc"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create the feedback table, with one row per rated message or tool call."""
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


def downgrade() -> None:
    """Drop the feedback table and its ratings."""
    op.drop_table("feedback")
