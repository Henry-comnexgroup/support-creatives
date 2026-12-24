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
