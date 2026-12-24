"""Shared pytest configuration and fixtures."""

import shutil
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import Settings
from app.main import create_app
from app.migrate import upgrade


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Skip tests marked `linux` anywhere but Linux (they run in the Docker test image)."""
    if sys.platform == "linux":
        return
    skip_linux = pytest.mark.skip(
        reason="needs Linux and the Camoucat browser; runs in the Docker test image"
    )
    for item in items:
        if "linux" in item.keywords:
            item.add_marker(skip_linux)


@pytest.fixture(scope="session")
def migrated_db_template(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Run the real migrations once per session; each test gets a copy of the result."""
    path = tmp_path_factory.mktemp("template") / "template.db"
    upgrade(f"sqlite:///{path.as_posix()}")
    return path


def make_settings(tmp_path: Path, template: Path, env: str = "test") -> Settings:
    database = tmp_path / "app.db"
    shutil.copyfile(template, database)
    keys = {}
    if env != "test":
        keys = {"secret_key": "k" * 48, "encryption_key": Fernet.generate_key().decode()}
    return Settings(
        _env_file=None,
        env=env,
        database_url=f"sqlite:///{database.as_posix()}",
        data_dir=tmp_path / "data",
        **keys,
    )


@pytest.fixture
def settings(tmp_path: Path, migrated_db_template: Path) -> Settings:
    return make_settings(tmp_path, migrated_db_template)


@pytest.fixture
def prod_client(tmp_path: Path, migrated_db_template: Path) -> Iterator[TestClient]:
    with TestClient(create_app(make_settings(tmp_path, migrated_db_template, "prod"))) as client:
        yield client


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    return create_app(settings)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def db(app: FastAPI) -> Iterator[Session]:
    with app.state.sessionmaker() as session:
        yield session
