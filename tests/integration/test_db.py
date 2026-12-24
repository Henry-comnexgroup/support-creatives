from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import DbSession, make_engine
from app.migrate import head_revision


def test_sqlite_connections_use_wal_and_foreign_keys(tmp_path: Path) -> None:
    engine = make_engine(f"sqlite:///{(tmp_path / 'p.db').as_posix()}")

    with engine.connect() as conn:
        journal_mode = conn.execute(text("PRAGMA journal_mode")).scalar_one()
        foreign_keys = conn.execute(text("PRAGMA foreign_keys")).scalar_one()
    engine.dispose()

    assert journal_mode == "wal"
    assert foreign_keys == 1


def test_make_engine_creates_the_missing_parent_folder(tmp_path: Path) -> None:
    target = tmp_path / "nested" / "dir" / "app.db"
    engine = make_engine(f"sqlite:///{target.as_posix()}")

    with engine.connect():
        pass
    engine.dispose()

    assert target.exists()


def test_each_test_gets_its_own_migrated_database(settings: Settings, db: Session) -> None:
    version = db.execute(text("SELECT version_num FROM alembic_version")).scalar_one()

    assert version == head_revision()
    assert settings.database_url.endswith("/app.db")


def test_get_db_gives_each_request_a_session(app: FastAPI) -> None:
    @app.get("/_probe-db")
    def probe(db: DbSession) -> dict[str, int]:
        return {"one": db.execute(text("SELECT 1")).scalar_one()}

    with TestClient(app) as client:
        assert client.get("/_probe-db").json() == {"one": 1}
