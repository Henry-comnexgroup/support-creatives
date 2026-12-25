"""media: types users give files (D30) and a file name users can change (D31)

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-25

`media_items.name` starts as a copy of `original_name`, which stays as uploaded; `name_key` was
computed from that same name, so it needs no update.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | Sequence[str] | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "media_types",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("name_key", sa.String(length=50), nullable=False),
        sa.Column("created_by_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            name=op.f("fk_media_types_created_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_media_types")),
        sa.UniqueConstraint("name_key", name=op.f("uq_media_types_name_key")),
    )
    with op.batch_alter_table("media_items", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("name", sa.String(length=255), nullable=False, server_default="")
        )
        batch_op.add_column(sa.Column("type_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            batch_op.f("fk_media_items_type_id_media_types"),
            "media_types",
            ["type_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index("ix_media_items_type_id_created_at", ["type_id", "created_at"])
        batch_op.create_index("ix_media_items_source_created_at", ["source", "created_at"])
    op.execute("UPDATE media_items SET name = original_name")
    with op.batch_alter_table("media_items", schema=None) as batch_op:
        batch_op.alter_column("name", server_default=None)


def downgrade() -> None:
    with op.batch_alter_table("media_items", schema=None) as batch_op:
        batch_op.drop_index("ix_media_items_source_created_at")
        batch_op.drop_index("ix_media_items_type_id_created_at")
        batch_op.drop_constraint(
            batch_op.f("fk_media_items_type_id_media_types"), type_="foreignkey"
        )
        batch_op.drop_column("type_id")
        batch_op.drop_column("name")
    op.drop_table("media_types")
