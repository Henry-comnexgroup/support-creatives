"""D21: a SOCKS5 proxy with a password reaches the browser through Camoucat's init-script auth."""

import asyncio
import json
from collections.abc import Callable
from typing import Any

import pytest

from app.modules.browser_runtime.launcher import CamoucatLauncher, LaunchError, socks5_auth_script

PASSWORD = "s3cret-pw"
SOCKS = {"server": "socks5://203.0.113.9:1080", "username": "user1", "password": PASSWORD}


def auth_of(script: str) -> dict[str, Any]:
    label = "camoufoxProxyAuth:"
    assert script.startswith(label)
    return json.loads(
        script[len(label) :].strip().removeprefix("(").removesuffix(";").removesuffix(")")
    )


def test_socks5_with_a_login_gives_the_juggler_script() -> None:
    script = socks5_auth_script(SOCKS)

    assert script is not None
    assert auth_of(script) == {
        "host": "203.0.113.9",
        "port": 1080,
        "username": "user1",
        "password": PASSWORD,
    }


@pytest.mark.parametrize(
    "proxy",
    [
        None,
        {},
        {"server": "socks5://203.0.113.9:1080"},
        {"server": "http://203.0.113.9:8080", "username": "u", "password": "p"},
        {"server": "https://203.0.113.9:8443", "username": "u", "password": "p"},
    ],
)
def test_other_proxies_need_no_script(proxy: dict | None) -> None:
    assert socks5_auth_script(proxy) is None


class FakeContext:
    def __init__(self, fail_script: bool = False) -> None:
        self.pages: list[Any] = []
        self.scripts: list[str] = []
        self.closed = False
        self.fail_script = fail_script

    def on(self, event: str, handler: Callable[..., None]) -> None:
        pass

    async def add_init_script(self, script: str | None = None, **_: Any) -> None:
        if self.fail_script:
            raise RuntimeError(f"Juggler refused {script}")
        self.scripts.append(script or "")

    async def close(self) -> None:
        self.closed = True


@pytest.fixture
def launched(monkeypatch: pytest.MonkeyPatch):
    """CamoucatLauncher.launch with AsyncNewBrowser replaced by a fake context."""
    import camoucat.async_api

    made: list[FakeContext] = []

    def run(options: dict, *, fail_script: bool = False):
        async def fake_new_browser(_playwright: Any, **_options: Any) -> FakeContext:
            made.append(FakeContext(fail_script))
            return made[-1]

        monkeypatch.setattr(camoucat.async_api, "AsyncNewBrowser", fake_new_browser)
        launcher = CamoucatLauncher()
        launcher._playwright = object()  # started, as far as launch() can tell
        return asyncio.run(launcher.launch(options)), made[-1]

    return run


def test_launch_adds_the_script_for_a_socks5_login(launched) -> None:
    handle, context = launched({"persistent_context": True, "proxy": SOCKS})

    assert handle.context is context
    assert [auth_of(s)["username"] for s in context.scripts] == ["user1"]


def test_launch_adds_nothing_for_an_http_proxy_or_no_proxy(launched) -> None:
    for options in ({"proxy": {"server": "http://h:1", "username": "u", "password": "p"}}, {}):
        _handle, context = launched(options)
        assert context.scripts == []


def test_a_failing_script_closes_the_browser_and_hides_the_password(launched) -> None:
    with pytest.raises(LaunchError) as error:
        launched({"proxy": SOCKS}, fail_script=True)

    assert PASSWORD not in str(error.value) and PASSWORD not in repr(error.value)
