"""gmail_accounts: the code and the Muse cookie pasted with an account (D38)

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-26

extra_code_encrypted (column 3 of an `email|password|code|cookie` line, kind unknown) and
cookies_encrypted (the cookie as pasted), both encrypted like the password; cookie_state
('', 'untried', 'used', 'dead') and cookie_tried_at record the cookie's one try at a Muse login.

Plain SQLite ALTER TABLE (ADD COLUMN, DROP COLUMN) as in 0015, so the table is not rebuilt and
the foreign keys pointing at it stay as they are.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0016"
down_revision: str | Sequence[str] | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

COLUMNS = (
    ("extra_code_encrypted", "TEXT DEFAULT '' NOT NULL"),
    ("cookies_encrypted", "TEXT DEFAULT '' NOT NULL"),
    ("cookie_state", "VARCHAR(8) DEFAULT '' NOT NULL"),
    ("cookie_tried_at", "DATETIME"),
)


def upgrade() -> None:
    for name, kind in COLUMNS:
        op.execute(f"ALTER TABLE gmail_accounts ADD COLUMN {name} {kind}")


def downgrade() -> None:
    for name, _kind in reversed(COLUMNS):
        op.execute(f"ALTER TABLE gmail_accounts DROP COLUMN {name}")
