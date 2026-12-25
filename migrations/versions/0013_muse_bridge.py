"""muse-bridge: Muse settings per conversation, sends to tool-muse, a note under messages (D32)

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-25

The muse.use permission needs no data step: the startup sync adds a new key and grants it to its
default role (member) once, as for every permission.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | Sequence[str] | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "muse_conversations",
        sa.Column("conversation_id", sa.Integer(), nullable=False),
        sa.Column("gmail_account_id", sa.Integer(), nullable=True),
        sa.Column("ratio", sa.String(length=5), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "ratio IN ('9:16', '16:9', '1:1')", name=op.f("ck_muse_conversations_ratio")
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["chat_conversations.id"],
            name=op.f("fk_muse_conversations_conversation_id_chat_conversations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["gmail_account_id"],
            ["gmail_accounts.id"],
            name=op.f("fk_muse_conversations_gmail_account_id_gmail_accounts"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("conversation_id", name=op.f("pk_muse_conversations")),
    )
    op.create_table(
        "muse_jobs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("message_id", sa.Integer(), nullable=False),
        sa.Column("gmail_account_id", sa.Integer(), nullable=True),
        sa.Column("runner_job_id", sa.String(length=40), nullable=True),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("error_kind", sa.String(length=12), nullable=False),
        sa.Column("error", sa.String(length=500), nullable=False),
        sa.Column("thread_url", sa.String(length=300), nullable=False),
        sa.Column("video_media_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "status IN ('preparing', 'queued', 'running', 'done', 'failed')",
            name=op.f("ck_muse_jobs_status"),
        ),
        sa.CheckConstraint(
            "error_kind IN ('', 'logout', 'quota_week', 'quota_time', 'other')",
            name=op.f("ck_muse_jobs_error_kind"),
        ),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["chat_messages.id"],
            name=op.f("fk_muse_jobs_message_id_chat_messages"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["gmail_account_id"],
            ["gmail_accounts.id"],
            name=op.f("fk_muse_jobs_gmail_account_id_gmail_accounts"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["video_media_id"],
            ["media_items.id"],
            name=op.f("fk_muse_jobs_video_media_id_media_items"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_muse_jobs")),
    )
    op.create_index("ix_muse_jobs_status", "muse_jobs", ["status"])
    op.create_index("ix_muse_jobs_message", "muse_jobs", ["message_id", "id"])
    op.add_column("chat_messages", sa.Column("delivery_note", sa.String(length=200), nullable=True))


def downgrade() -> None:
    # Drop the column in place (SQLite >= 3.35). Batch mode would rebuild chat_messages; dropping
    # the old table with foreign keys on deletes every chat_message_media row (ON DELETE CASCADE).
    op.execute("ALTER TABLE chat_messages DROP COLUMN delivery_note")
    op.drop_index("ix_muse_jobs_message", table_name="muse_jobs")
    op.drop_index("ix_muse_jobs_status", table_name="muse_jobs")
    op.drop_table("muse_jobs")
    op.drop_table("muse_conversations")
