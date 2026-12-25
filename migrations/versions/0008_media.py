"""media: the media store (kho media), one row per distinct image or video

Revision ID: 0008
Revises: 0006
Create Date: 2026-12-25

0007 belongs to feat/xpaths-auto-code (not merged yet). Whichever branch reaches main second points
its first migration at the other's head, so the chain stays a single line.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | Sequence[str] | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "media_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("format", sa.String(length=10), nullable=False),
        sa.Column("mime", sa.String(length=50), nullable=False),
        sa.Column("original_name", sa.String(length=255), nullable=False),
        sa.Column("name_key", sa.String(length=255), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("thumb_status", sa.String(length=12), nullable=False),
        sa.Column("thumb_format", sa.String(length=4), nullable=True),
        sa.Column("source", sa.String(length=10), nullable=False),
        sa.Column("created_by_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("kind IN ('image', 'video')", name=op.f("ck_media_items_kind")),
        sa.CheckConstraint(
            "source IN ('upload', 'paste', 'incoming', 'demo')", name=op.f("ck_media_items_source")
        ),
        sa.CheckConstraint(
            "thumb_format IS NULL OR thumb_format IN ('webp', 'jpeg')",
            name=op.f("ck_media_items_thumb_format"),
        ),
        sa.CheckConstraint(
            "thumb_status IN ('pending', 'ready', 'unsupported')",
            name=op.f("ck_media_items_thumb_status"),
        ),
        sa.CheckConstraint("size_bytes >= 0", name=op.f("ck_media_items_size_bytes")),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            name=op.f("fk_media_items_created_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_media_items")),
        sa.UniqueConstraint("sha256", name=op.f("uq_media_items_sha256")),
    )
    op.create_index(op.f("ix_media_items_created_at"), "media_items", ["created_at"], unique=False)
    op.create_index(
        "ix_media_items_kind_created_at", "media_items", ["kind", "created_at"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_media_items_kind_created_at", table_name="media_items")
    op.drop_index(op.f("ix_media_items_created_at"), table_name="media_items")
    op.drop_table("media_items")
