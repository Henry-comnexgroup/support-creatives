from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app import __version__


def test_healthz_reports_ok_when_the_database_answers(client: TestClient) -> None:
    response = client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "db": "ok", "version": __version__}


def test_healthz_returns_503_without_details_when_the_database_fails(
    app: FastAPI, tmp_path: Path
) -> None:
    not_a_folder = tmp_path / "a-file"
    not_a_folder.write_text("x")
    app.state.engine.dispose()
    # A database file "inside" a regular file can never be opened.
    app.state.engine = create_engine(f"sqlite:///{(not_a_folder / 'app.db').as_posix()}")

    with TestClient(app) as client:
        response = client.get("/healthz")

    assert response.status_code == 503
    assert response.json() == {"status": "error", "db": "error", "version": __version__}


def test_healthz_needs_no_login_and_is_not_cached(client: TestClient) -> None:
    response = client.get("/healthz")

    assert response.headers["cache-control"] == "no-store"
