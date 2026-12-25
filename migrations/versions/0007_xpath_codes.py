"""xpath_codes: every XPath code ever issued, so a code is never given twice

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-25
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | Sequence[str] | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "xpath_codes",
        sa.Column("code", sa.String(length=100), nullable=False),
        sa.Column("issued_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("code", name=op.f("pk_xpath_codes")),
    )
    # the codes in use were issued already
    op.execute("INSERT INTO xpath_codes (code, issued_at) SELECT code, created_at FROM xpaths")


def downgrade() -> None:
    op.drop_table("xpath_codes")
