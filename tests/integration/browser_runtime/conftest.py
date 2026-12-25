import time
from collections.abc import Callable, Iterator

import pytest
from fastapi import FastAPI

from tests.integration.proxies.conftest import http_proxy_port as http_proxy_port
from tests.integration.proxies.conftest import ip_url as ip_url
from tests.support.browser import FakeLauncher


def wait_until(condition: Callable[[], bool], timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return
        time.sleep(0.01)
    raise AssertionError("condition not met in time")


@pytest.fixture
def launcher() -> FakeLauncher:
    return FakeLauncher()


@pytest.fixture
def runtime_app(app: FastAPI, launcher: FakeLauncher) -> Iterator[FastAPI]:
    """The app with a fake launcher, local checks, and room for every browser check."""
    app.state.browser_launcher_factory = lambda: launcher
    app.state.settings = app.state.settings.model_copy(
        update={
            "browser_min_free_mb": 1,
            "browser_min_free_disk_mb": 1,
            "browser_min_free_shm_mb": 1,
        }
    )
    yield app
    for hook in list(app.state.shutdown_hooks):  # what the lifespan does at shutdown
        hook()
