"""Startup and shutdown hooks: modules start background work with the app and stop it after."""

from fastapi import FastAPI
from fastapi.testclient import TestClient


def test_startup_hooks_run_before_requests_and_shutdown_hooks_after(app: FastAPI) -> None:
    calls: list[str] = []
    app.state.startup_hooks.append(lambda: calls.append("start"))
    app.state.shutdown_hooks.append(lambda: calls.append("stop"))

    with TestClient(app) as client:
        client.get("/healthz")
        assert calls == ["start"]

    assert calls == ["start", "stop"]


def test_a_failing_startup_hook_does_not_stop_the_app(app: FastAPI) -> None:
    def broken() -> None:
        raise RuntimeError("worker could not start")

    app.state.startup_hooks.insert(0, broken)

    with TestClient(app) as client:
        assert client.get("/healthz").status_code == 200
