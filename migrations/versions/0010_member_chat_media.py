"""member: only chat and the media store (D27)

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-25

Data only. The member role keeps chat.use, media.view, media.upload and media.manage (D31) and loses
every other permission, including ones an admin ticked by hand. A key missing from `permissions`
(a new database, or media.manage before the first start that knows it) is skipped: the startup sync
grants it to member through default_roles. Other roles are never touched.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | Sequence[str] | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

KEEP = ("chat.use", "media.view", "media.upload", "media.manage")
# what member held by default before D27 (D15, D16, D18, D19)
FORMER = (
    "proxies.view",
    "proxies.manage",
    "gmail.view",
    "gmail.manage",
    "gmail.reveal",
    "profiles.view",
    "profiles.manage",
    "browser.run",
)


def _keys(keys: Sequence[str]) -> sa.BindParameter[list[str]]:
    return sa.bindparam("keys", value=list(keys), expanding=True)


def _grant(keys: Sequence[str]) -> None:
    """Give member every key of `keys` that exists and it does not hold yet."""
    op.execute(
        sa.text(
            "INSERT INTO role_permissions (role_id, permission_key) "
            "SELECT r.id, p.key FROM roles r JOIN permissions p ON p.key IN :keys "
            "WHERE r.key = 'member' AND NOT EXISTS (SELECT 1 FROM role_permissions rp "
            "WHERE rp.role_id = r.id AND rp.permission_key = p.key)"
        ).bindparams(_keys(keys))
    )


def upgrade() -> None:
    op.execute(
        sa.text(
            "DELETE FROM role_permissions "
            "WHERE role_id IN (SELECT id FROM roles WHERE key = 'member') "
            "AND permission_key NOT IN :keys"
        ).bindparams(_keys(KEEP))
    )
    _grant(KEEP)


def downgrade() -> None:
    _grant(FORMER)
