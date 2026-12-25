"""profiles: browser profiles and the Gmail accounts given to them

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-25
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "profiles",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("name_key", sa.String(length=100), nullable=False),
        sa.Column("notes", sa.String(length=500), nullable=False),
        sa.Column("os", sa.String(length=10), nullable=False),
        sa.Column("fingerprint", sa.LargeBinary(), nullable=False),
        sa.Column("user_agent", sa.String(length=500), nullable=False),
        sa.Column("screen_width", sa.Integer(), nullable=True),
        sa.Column("screen_height", sa.Integer(), nullable=True),
        sa.Column("cpu_cores", sa.Integer(), nullable=True),
        sa.Column("gpu_renderer", sa.String(length=300), nullable=False),
        sa.Column("fingerprint_created_at", sa.DateTime(), nullable=False),
        sa.Column("data_key", sa.String(length=32), nullable=False),
        sa.Column("proxy_id", sa.Integer(), nullable=True),
        sa.Column("last_opened_at", sa.DateTime(), nullable=True),
        sa.Column("created_by_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            name=op.f("fk_profiles_created_by_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["proxy_id"],
            ["proxies.id"],
            name=op.f("fk_profiles_proxy_id_proxies"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_profiles")),
        sa.UniqueConstraint("data_key", name=op.f("uq_profiles_data_key")),
        sa.UniqueConstraint("name_key", name=op.f("uq_profiles_name_key")),
    )
    op.create_index(op.f("ix_profiles_proxy_id"), "profiles", ["proxy_id"], unique=False)
    op.create_table(
        "profile_gmail_accounts",
        sa.Column("profile_id", sa.Integer(), nullable=False),
        sa.Column("gmail_account_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["gmail_account_id"],
            ["gmail_accounts.id"],
            name=op.f("fk_profile_gmail_accounts_gmail_account_id_gmail_accounts"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["profile_id"],
            ["profiles.id"],
            name=op.f("fk_profile_gmail_accounts_profile_id_profiles"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "profile_id", "gmail_account_id", name=op.f("pk_profile_gmail_accounts")
        ),
        sa.UniqueConstraint(
            "gmail_account_id", name=op.f("uq_profile_gmail_accounts_gmail_account_id")
        ),
    )


def downgrade() -> None:
    op.drop_table("profile_gmail_accounts")
    op.drop_index(op.f("ix_profiles_proxy_id"), table_name="profiles")
    op.drop_table("profiles")
