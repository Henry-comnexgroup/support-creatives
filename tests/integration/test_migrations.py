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
