"""Shared throwaway servers for the proxy tests (session-wide, cheap to keep running)."""

from collections.abc import Iterator

import pytest

from tests.support import proxies as servers

CREDENTIALS = ("nguoi-dung", "mat:khau@1")


@pytest.fixture(scope="session")
def ip_url() -> Iterator[str]:
    with servers.ip_echo_server() as port:
        yield f"http://127.0.0.1:{port}"


@pytest.fixture(scope="session")
def http_proxy_port() -> Iterator[int]:
    with servers.http_proxy() as port:
        yield port


@pytest.fixture(scope="session")
def http_proxy_auth_port() -> Iterator[int]:
    with servers.http_proxy(CREDENTIALS) as port:
        yield port


@pytest.fixture(scope="session")
def socks_port() -> Iterator[int]:
    with servers.socks5_proxy() as port:
        yield port


@pytest.fixture(scope="session")
def socks_auth_port() -> Iterator[int]:
    with servers.socks5_proxy(CREDENTIALS) as port:
        yield port


@pytest.fixture
def checking(app, ip_url: str):  # type: ignore[no-untyped-def]
    """Point the app's proxy checks at the local IP echo server instead of the internet."""
    app.state.settings = app.state.settings.model_copy(
        update={"proxy_check_url": f"{ip_url}/ip", "proxy_check_timeout": 5}
    )
    return app


def add_proxy(app, host: str, port: int, scheme: str = "http", **login: str) -> int:  # type: ignore[no-untyped-def]
    from app.modules.proxies import service
    from app.modules.proxies.service import ProxyForm

    with app.state.sessionmaker() as db:
        form = ProxyForm(scheme=scheme, host=host, port=str(port), **login)
        return service.create_proxy(db, app.state.cipher, form).id
