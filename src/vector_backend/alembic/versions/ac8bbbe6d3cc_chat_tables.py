"""chat tables

Revision ID: ac8bbbe6d3cc
Revises:
Create Date: 2026-12-26
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "ac8bbbe6d3cc"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create conversations, messages, and tool_calls, with their indexes."""
    op.create_table(
        "conversations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("created_at", sa.TIMESTAMP(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.Column("title", sa.Text(), nullable=True),
    )
    op.create_index("idx_conv_user_time", "conversations", ["user_id", "created_at"])

    op.create_table(
        "messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("ts", sa.TIMESTAMP(timezone=True),
                  server_default=sa.func.now(), nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=True),
    )
    op.create_index("idx_msg_conv_ts", "messages", ["conversation_id", "ts"])

    op.create_table(
        "tool_calls",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("message_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("messages.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tool_name", sa.String(), nullable=False),
        sa.Column("args_json", sa.JSON(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
    )


def downgrade() -> None:
    """Drop the three tables and everything stored in them."""
    op.drop_table("tool_calls")
    op.drop_index("idx_msg_conv_ts", table_name="messages")
    op.drop_table("messages")
    op.drop_index("idx_conv_user_time", table_name="conversations")
    op.drop_table("conversations")
