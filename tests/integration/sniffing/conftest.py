import pytest
from fastapi import FastAPI

from tests.integration.browser_runtime.conftest import runtime_app as runtime_app
from tests.integration.browser_runtime.conftest import wait_until as wait_until
from tests.integration.proxies.conftest import http_proxy_port as http_proxy_port
from tests.integration.proxies.conftest import ip_url as ip_url
from tests.support.browser import FakeLauncher
from tests.unit.sniffing.fakes import FakeContext


@pytest.fixture
def launcher() -> FakeLauncher:
    """A launcher whose browsers have a fake context the tests can emit network events on."""
    return FakeLauncher(context_factory=FakeContext)


@pytest.fixture
def ready(runtime_app: FastAPI, ip_url: str) -> FastAPI:
    """Machine-IP checks go to the local echo server."""
    runtime_app.state.settings = runtime_app.state.settings.model_copy(
        update={"proxy_check_url": f"{ip_url}/ip", "proxy_check_timeout": 3}
    )
    return runtime_app
