import tomllib
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

import app as app_package
from app.config import Settings

ROOT = Path(__file__).resolve().parents[2]


def test_unknown_path_returns_404(client: TestClient) -> None:
    assert client.get("/khong-ton-tai").status_code == 404


def test_api_docs_are_not_published(client: TestClient) -> None:
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404, path


def test_settings_are_kept_on_app_state(app: FastAPI, settings: Settings) -> None:
    assert app.state.settings is settings


def test_version_matches_pyproject() -> None:
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))

    assert app_package.__version__ == pyproject["project"]["version"]
