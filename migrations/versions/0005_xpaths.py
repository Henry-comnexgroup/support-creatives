"""xpaths: XPath values with a fixed code, and the history of their values

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-25
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "xpaths",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=100), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column("updated_by_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["updated_by_id"],
            ["users.id"],
            name=op.f("fk_xpaths_updated_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_xpaths")),
        sa.UniqueConstraint("code", name=op.f("uq_xpaths_code")),
    )
    op.create_table(
        "xpath_revisions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("xpath_id", sa.Integer(), nullable=False),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("changed_by_id", sa.Integer(), nullable=True),
        sa.Column("changed_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["changed_by_id"],
            ["users.id"],
            name=op.f("fk_xpath_revisions_changed_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["xpath_id"],
            ["xpaths.id"],
            name=op.f("fk_xpath_revisions_xpath_id_xpaths"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_xpath_revisions")),
    )
    op.create_index(
        "ix_xpath_revisions_xpath_id_id", "xpath_revisions", ["xpath_id", "id"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_xpath_revisions_xpath_id_id", table_name="xpath_revisions")
    op.drop_table("xpath_revisions")
    op.drop_table("xpaths")
