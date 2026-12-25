"""Startup and shutdown hooks: modules start background work with the app and stop it after."""

from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager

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


def test_lifespan_contexts_wrap_the_running_app_in_order(app: FastAPI) -> None:
    calls: list[str] = []

    def context(name: str) -> Callable[[], AbstractAsyncContextManager[None]]:
        @asynccontextmanager
        async def run() -> AsyncIterator[None]:
            calls.append(f"enter {name}")
            yield
            calls.append(f"exit {name}")

        return run

    app.state.lifespan_contexts.extend([context("a"), context("b")])
    app.state.shutdown_hooks.append(lambda: calls.append("stop"))

    with TestClient(app) as client:
        client.get("/healthz")
        assert calls == ["enter a", "enter b"]

    assert calls == ["enter a", "enter b", "exit b", "exit a", "stop"]


def test_a_failing_lifespan_context_does_not_stop_the_app(app: FastAPI) -> None:
    @asynccontextmanager
    async def broken() -> AsyncIterator[None]:
        raise RuntimeError("could not start")
        yield  # pragma: no cover

    app.state.lifespan_contexts.append(broken)

    with TestClient(app) as client:
        assert client.get("/healthz").status_code == 200


def test_a_failing_startup_hook_does_not_stop_the_app(app: FastAPI) -> None:
    def broken() -> None:
        raise RuntimeError("worker could not start")

    app.state.startup_hooks.insert(0, broken)

    with TestClient(app) as client:
        assert client.get("/healthz").status_code == 200
