"""Shared pytest configuration and fixtures."""

import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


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


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        env="test",
        database_url=f"sqlite:///{(tmp_path / 'app.db').as_posix()}",
        data_dir=tmp_path / "data",
    )


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    return create_app(settings)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client
