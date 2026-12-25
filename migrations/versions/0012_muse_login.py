"""muse-login: the muse.ai session of each Gmail (cookies, state, quota block) (D32)

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-25
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | Sequence[str] | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "muse_accounts",
        sa.Column("gmail_account_id", sa.Integer(), nullable=False),
        sa.Column("cookies", sa.Text(), nullable=False),
        sa.Column("cookies_at", sa.DateTime(), nullable=True),
        sa.Column("state", sa.String(length=12), nullable=False),
        sa.Column("state_message", sa.String(length=500), nullable=False),
        sa.Column("blocked_until", sa.DateTime(), nullable=True),
        sa.Column("block_kind", sa.String(length=4), nullable=False),
        sa.Column("block_message", sa.String(length=600), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["gmail_account_id"],
            ["gmail_accounts.id"],
            name=op.f("fk_muse_accounts_gmail_account_id_gmail_accounts"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("gmail_account_id", name=op.f("pk_muse_accounts")),
    )


def downgrade() -> None:
    op.drop_table("muse_accounts")
