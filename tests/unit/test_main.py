import tomllib
from pathlib import Path

from fastapi.testclient import TestClient

import app
from app.main import create_app

ROOT = Path(__file__).resolve().parents[2]


def test_unknown_path_returns_404() -> None:
    client = TestClient(create_app())

    assert client.get("/khong-ton-tai").status_code == 404


def test_api_docs_are_not_published() -> None:
    client = TestClient(create_app())

    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404, path


def test_version_matches_pyproject() -> None:
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))

    assert app.__version__ == pyproject["project"]["version"]
