"""muse-bridge: a conversation and a job make a video or an image (D36)

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-26

muse_conversations.kind and muse_jobs.kind ('video' / 'image'; existing rows read as 'video');
muse_jobs.video_media_id becomes result_media_id, since it now holds images too.

Plain SQLite ALTER TABLE (ADD COLUMN with its own CHECK, RENAME COLUMN, DROP COLUMN), so no
table is rebuilt and the foreign keys pointing at these tables stay as they are (compare 0011).
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0015"
down_revision: str | Sequence[str] | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("muse_conversations", "muse_jobs")


def upgrade() -> None:
    for table in TABLES:
        op.execute(
            f"ALTER TABLE {table} ADD COLUMN kind VARCHAR(5) DEFAULT 'video' NOT NULL "
            f"CONSTRAINT ck_{table}_kind CHECK (kind IN ('video', 'image'))"
        )
    op.execute("ALTER TABLE muse_jobs RENAME COLUMN video_media_id TO result_media_id")


def downgrade() -> None:
    op.execute("ALTER TABLE muse_jobs RENAME COLUMN result_media_id TO video_media_id")
    for table in TABLES:
        op.execute(f"ALTER TABLE {table} DROP COLUMN kind")
