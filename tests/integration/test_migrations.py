from pathlib import Path

import sqlalchemy as sa
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import text

import app.models  # noqa: F401 - registers every model on Base.metadata
from app.db import Base, make_engine
from app.migrate import downgrade, head_revision, upgrade


def sqlite_url(path: Path) -> str:
    return f"sqlite:///{path.as_posix()}"


def test_upgrade_then_downgrade_on_an_empty_database(tmp_path: Path) -> None:
    url = sqlite_url(tmp_path / "m.db")
    engine = make_engine(url)

    upgrade(url)
    with engine.connect() as conn:
        version = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    downgrade(url, "base")
    with engine.connect() as conn:
        remaining = conn.execute(text("SELECT count(*) FROM alembic_version")).scalar_one()
    engine.dispose()

    assert version == head_revision()
    assert remaining == 0


def test_models_match_migrations(tmp_path: Path) -> None:
    url = sqlite_url(tmp_path / "m.db")
    upgrade(url)
    engine = make_engine(url)

    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    engine.dispose()

    assert diff == []


def test_0007_copies_the_codes_in_use_and_downgrades_and_upgrades_again(tmp_path: Path) -> None:
    url = sqlite_url(tmp_path / "m.db")
    engine = make_engine(url)
    upgrade(url, "0006")
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO xpaths (code, value, description, created_at, updated_at) VALUES "
                "('gmail.login.email_input', '//a', '', '2026-12-01', '2026-12-01'),"
                "('gmail.login.next', '//b', '', '2026-12-02', '2026-12-02')"
            )
        )

    upgrade(url)
    with engine.connect() as conn:
        codes = conn.execute(text("SELECT code FROM xpath_codes ORDER BY code")).scalars().all()
    downgrade(url, "0006")
    tables = sa.inspect(engine).get_table_names()
    upgrade(url)
    with engine.connect() as conn:
        again = conn.execute(text("SELECT count(*) FROM xpath_codes")).scalar_one()
    engine.dispose()

    assert codes == ["gmail.login.email_input", "gmail.login.next"]
    assert "xpath_codes" not in tables and "xpaths" in tables
    assert again == 2


FORMER_MEMBER = (
    "proxies.view",
    "proxies.manage",
    "gmail.view",
    "gmail.manage",
    "gmail.reveal",
    "profiles.view",
    "profiles.manage",
    "browser.run",
)


def _role_keys(conn: sa.Connection, role: str) -> set[str]:
    rows = conn.execute(
        text(
            "SELECT rp.permission_key FROM role_permissions rp "
            "JOIN roles r ON r.id = rp.role_id WHERE r.key = :role"
        ),
        {"role": role},
    )
    return set(rows.scalars())


def test_0010_leaves_member_with_chat_and_media_only_and_downgrades(tmp_path: Path) -> None:
    url = sqlite_url(tmp_path / "m.db")
    engine = make_engine(url)
    upgrade(url, "0009")
    keys = (*FORMER_MEMBER, "chat.use", "media.view", "media.upload", "xpaths.view")
    with engine.begin() as conn:
        for key in keys:
            conn.execute(
                text(
                    "INSERT INTO permissions (key, label, group_label, description, created_at) "
                    "VALUES (:key, :key, 'g', '', '2026-12-01')"
                ),
                {"key": key},
            )
        conn.execute(
            text(
                "INSERT INTO roles (key, name, description, is_system, created_at, updated_at) "
                "VALUES ('helpers', 'Hỗ trợ', '', 0, '2026-12-01', '2026-12-01')"
            )
        )
        grants = [("member", key) for key in keys if key != "media.upload"]
        grants.append(("helpers", "proxies.view"))
        for role, key in grants:  # member: every old default but media.upload, plus a hand tick
            conn.execute(
                text(
                    "INSERT INTO role_permissions (role_id, permission_key) "
                    "SELECT id, :key FROM roles WHERE key = :role"
                ),
                {"role": role, "key": key},
            )

    upgrade(url)
    with engine.connect() as conn:
        member, helpers = _role_keys(conn, "member"), _role_keys(conn, "helpers")
    downgrade(url, "0009")
    with engine.connect() as conn:
        restored = _role_keys(conn, "member")
    upgrade(url)
    with engine.connect() as conn:
        again = _role_keys(conn, "member")
    engine.dispose()

    assert member == {"chat.use", "media.view", "media.upload"}
    assert helpers == {"proxies.view"}  # other roles are never touched
    assert restored == {"chat.use", "media.view", "media.upload", *FORMER_MEMBER}
    assert again == member


def test_0011_copies_the_names_and_starts_untyped_and_downgrades(tmp_path: Path) -> None:
    url = sqlite_url(tmp_path / "m.db")
    engine = make_engine(url)
    upgrade(url, "0010")
    with engine.begin() as conn:
        for n, name in enumerate(("IMG_1.jpg", "Áo beige.png")):
            conn.execute(
                text(
                    "INSERT INTO media_items (sha256, kind, format, mime, original_name, name_key, "
                    "size_bytes, thumb_status, source, created_at) VALUES (:sha, 'image', 'jpeg', "
                    "'image/jpeg', :name, :name, 10, 'pending', 'upload', '2026-12-01')"
                ),
                {"sha": f"{n:064x}", "name": name},
            )

    upgrade(url)
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT name, original_name, type_id FROM media_items ORDER BY id")
        ).all()
    downgrade(url, "0010")
    tables = sa.inspect(engine).get_table_names()
    columns = {c["name"] for c in sa.inspect(engine).get_columns("media_items")}
    upgrade(url)
    engine.dispose()

    assert [tuple(row) for row in rows] == [
        ("IMG_1.jpg", "IMG_1.jpg", None),
        ("Áo beige.png", "Áo beige.png", None),
    ]
    assert "media_types" not in tables and not {"name", "type_id"} & columns


def _file_in_a_message(conn: sa.Connection) -> None:
    """A user whose chat message carries a stored file: the chat's RESTRICT key points at it."""
    conn.execute(
        text(
            "INSERT INTO users (email, name, password_hash, is_active, must_change_password, "
            "created_at, updated_at) VALUES ('a@b.c', 'A', 'x', 1, 0, '2026-12-01', '2026-12-01')"
        )
    )
    conn.execute(
        text(
            "INSERT INTO media_items (sha256, kind, format, mime, original_name, name_key, "
            "size_bytes, thumb_status, source, created_at) VALUES (:sha, 'image', 'jpeg', "
            "'image/jpeg', 'a.jpg', 'a.jpg', 10, 'pending', 'upload', '2026-12-01')"
        ),
        {"sha": "a" * 64},
    )
    conn.execute(
        text(
            "INSERT INTO chat_conversations (owner_id, title, title_key, last_preview, created_at, "
            "updated_at) VALUES (1, 'Hội thoại 1', 'hội thoại 1', '', '2026-12-01', '2026-12-01')"
        )
    )
    conn.execute(
        text(
            "INSERT INTO chat_messages (conversation_id, direction, body, status, created_at) "
            "VALUES (1, 'out', '', 'saved', '2026-12-01')"
        )
    )
    conn.execute(
        text("INSERT INTO chat_message_media (message_id, position, media_id) VALUES (1, 0, 1)")
    )


def test_0011_upgrades_and_downgrades_while_a_message_carries_a_file(tmp_path: Path) -> None:
    url = sqlite_url(tmp_path / "m.db")
    engine = make_engine(url)  # foreign keys on, as on the bench
    upgrade(url, "0010")
    with engine.begin() as conn:
        _file_in_a_message(conn)

    upgrade(url)
    with engine.connect() as conn:
        name = conn.execute(text("SELECT name FROM media_items")).scalar_one()
    downgrade(url, "0010")
    with engine.connect() as conn:
        links = conn.execute(text("SELECT count(*) FROM chat_message_media")).scalar_one()
        violations = conn.execute(text("PRAGMA foreign_key_check")).all()
    upgrade(url)
    engine.dispose()

    assert name == "a.jpg"
    assert links == 1 and violations == []


def test_0011_recovers_from_an_earlier_attempt_that_stopped_half_way(tmp_path: Path) -> None:
    """SQLite commits DDL at once: a failed run of 0011 left its new table (and batch's copy)."""
    url = sqlite_url(tmp_path / "m.db")
    engine = make_engine(url)
    upgrade(url, "0010")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE media_types (id INTEGER PRIMARY KEY)"))
        conn.execute(text("CREATE TABLE _alembic_tmp_media_items (id INTEGER PRIMARY KEY)"))

    upgrade(url)
    tables = sa.inspect(engine).get_table_names()
    engine.dispose()

    assert "media_types" in tables and "_alembic_tmp_media_items" not in tables


def test_0015_reads_old_conversations_and_jobs_as_video_and_downgrades(tmp_path: Path) -> None:
    """D36: muse kind columns default to video; muse_jobs.video_media_id becomes result_media_id."""
    url = sqlite_url(tmp_path / "m.db")
    engine = make_engine(url)  # foreign keys on, as on the bench
    upgrade(url, "0014")
    with engine.begin() as conn:
        _file_in_a_message(conn)
        conn.execute(
            text(
                "INSERT INTO muse_conversations (conversation_id, ratio, updated_at) "
                "VALUES (1, '9:16', '2026-12-01')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO muse_jobs (message_id, status, error_kind, error, thread_url, "
                "video_media_id, created_at, updated_at) VALUES (1, 'done', '', '', '', 1, "
                "'2026-12-01', '2026-12-01')"
            )
        )

    upgrade(url)
    with engine.begin() as conn:
        conversation = conn.execute(text("SELECT kind FROM muse_conversations")).scalar_one()
        job = conn.execute(text("SELECT kind, result_media_id FROM muse_jobs")).one()
        try:
            conn.execute(text("UPDATE muse_jobs SET kind = 'gif'"))
            refused = False
        except sa.exc.IntegrityError:
            refused = True
    downgrade(url, "0014")
    with engine.connect() as conn:
        old = conn.execute(text("SELECT video_media_id FROM muse_jobs")).scalar_one()
        violations = conn.execute(text("PRAGMA foreign_key_check")).all()
    columns = {c["name"] for c in sa.inspect(engine).get_columns("muse_conversations")}
    upgrade(url)
    engine.dispose()

    assert conversation == "video"
    assert tuple(job) == ("video", 1)
    assert refused
    assert old == 1 and violations == []
    assert "kind" not in columns


def test_0016_adds_the_code_and_cookie_columns_empty_and_downgrades(tmp_path: Path) -> None:
    url = sqlite_url(tmp_path / "m.db")
    engine = make_engine(url)
    upgrade(url, "0015")
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO gmail_accounts (email, password_encrypted, recovery_email, "
                "recovery_phone, totp_secret_encrypted, backup_codes_encrypted, status, notes, "
                "created_at, updated_at) VALUES ('a@x.org', 'pw', '', '', '', '', 'new', '', "
                "'2026-12-01', '2026-12-01')"
            )
        )

    upgrade(url)
    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT extra_code_encrypted, cookies_encrypted, cookie_state, cookie_tried_at "
                "FROM gmail_accounts"
            )
        ).one()
    downgrade(url, "0015")
    columns = {c["name"] for c in sa.inspect(engine).get_columns("gmail_accounts")}
    upgrade(url)
    engine.dispose()

    assert tuple(row) == ("", "", "", None)
    assert not {"extra_code_encrypted", "cookies_encrypted", "cookie_state"} & columns
    assert "email" in columns
