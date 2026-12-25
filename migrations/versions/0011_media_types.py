"""media: types users give files (D30) and a file name users can change (D31)

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-25

`media_items.name` starts as a copy of `original_name`, which stays as uploaded; `name_key` was
computed from that same name, so it needs no update. The SQLite schema keeps DEFAULT '' on
`name`; the app always sets it.

Adding a column with a foreign key makes batch mode rebuild media_items: copy it, drop the old
table, rename the copy. Dropping the old table trips the chat's RESTRICT key
(chat_message_media.media_id) as soon as one message carries a file, so the rebuild runs with
foreign keys off, and `PRAGMA foreign_key_check` must come back empty afterwards. Ids are copied
as they are, so every key still points where it did.
"""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | Sequence[str] | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


@contextmanager
def _foreign_keys_off() -> Iterator[None]:
    """SQLite ignores this PRAGMA inside a transaction; this runs where none is open yet."""
    bind = op.get_bind()
    bind.exec_driver_sql("PRAGMA foreign_keys=OFF")
    if bind.exec_driver_sql("PRAGMA foreign_keys").scalar() != 0:
        raise RuntimeError("Không tắt được kiểm tra khóa ngoại để dựng lại bảng media_items.")
    yield
    broken = bind.exec_driver_sql("PRAGMA foreign_key_check").all()
    if broken:
        raise RuntimeError(f"Khóa ngoại sai sau khi dựng lại media_items: {broken[:5]}")
    bind.exec_driver_sql("PRAGMA foreign_keys=ON")  # no-op inside the copy's transaction


def upgrade() -> None:
    # SQLite commits DDL at once: an earlier run of this migration that stopped half way left
    # what it had created. Neither table exists at 0010, so dropping them loses nothing.
    op.execute("DROP TABLE IF EXISTS _alembic_tmp_media_items")
    op.execute("DROP TABLE IF EXISTS media_types")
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
    with _foreign_keys_off():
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


def downgrade() -> None:
    with _foreign_keys_off(), op.batch_alter_table("media_items", schema=None) as batch_op:
        batch_op.drop_index("ix_media_items_source_created_at")
        batch_op.drop_index("ix_media_items_type_id_created_at")
        batch_op.drop_constraint(
            batch_op.f("fk_media_items_type_id_media_types"), type_="foreignkey"
        )
        batch_op.drop_column("type_id")
        batch_op.drop_column("name")
    op.drop_table("media_types")
