"""antidetect-audit T3: the bench command `python -m app.tools.fpcheck` (on the fake launcher)."""

import itertools
import json
import logging
from typing import Any

import pytest
from fastapi import FastAPI

from app.tools import fpcheck as tool
from tests.integration.browser_runtime.conftest import wait_until
from tests.integration.profiles.conftest import add_profile
from tests.integration.proxies.conftest import add_proxy
from tests.support.browser import FakeLauncher

_launch_numbers = itertools.count()


class _ProbePage:
    def __init__(self, result: dict[str, Any]) -> None:
        self.url = "about:blank"
        self.result = result
        self.closed = False

    async def goto(self, url: str, **_: object) -> None:
        self.url = url

    async def evaluate(self, _script: str) -> dict[str, Any]:
        return self.result

    async def close(self) -> None:
        self.closed = True


class _ProbeContext:
    """A browser whose canvas differs between launches when `noisy` (as Camoucat's noise does)."""

    def __init__(self, noisy: bool) -> None:
        n = next(_launch_numbers)
        image = f"data:{n}" if noisy else "data:same"
        self.result = {
            "canvas": [image, image + ("x" if noisy else "")],
            "webgl": {"vendor": "Intel", "renderer": "Intel(R) HD Graphics 400, or similar"},
            "navigator": {"userAgent": "UA", "webdriver": False},
            "screen": {"width": 1920, "height": 1080},
            "timezone": "UTC",
            "languages": ["en-US"],
        }
        self.pages: list[Any] = [_ProbePage({})]

    async def new_page(self) -> _ProbePage:
        page = _ProbePage(self.result)
        self.pages.append(page)
        return page


@pytest.fixture
def ready(runtime_app: FastAPI, ip_url: str) -> FastAPI:
    runtime_app.state.settings = runtime_app.state.settings.model_copy(
        update={"proxy_check_url": f"{ip_url}/ip", "proxy_check_timeout": 3}
    )
    return runtime_app


def make_profile(app: FastAPI, **values: object) -> int:
    with app.state.sessionmaker() as db:
        return add_profile(db, **values).id


def test_one_launch_prints_the_report_as_json_and_closes_the_browser(
    ready: FastAPI, launcher: FakeLauncher, capsys: pytest.CaptureFixture[str]
) -> None:
    launcher.context_factory = lambda: _ProbeContext(noisy=False)
    profile_id = make_profile(ready, name="Hồ sơ đo")

    assert tool.main(["--profile", str(profile_id)], app=ready) == 0

    report = json.loads(capsys.readouterr().out)
    assert report["profile"] == {"id": profile_id, "name": "Hồ sơ đo", "os": "windows"}
    assert report["canvas_stable"] is True
    assert report["pages_at_open"] == ["about:blank"]
    assert report["launches"][0]["webgl"]["renderer"].startswith("Intel")
    assert launcher.calls_count == 1
    wait_until(lambda: launcher.running == 0)


def test_two_launches_compare_the_canvas_and_keep_the_leak_warnings(
    ready: FastAPI,
    launcher: FakeLauncher,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def noisy_context() -> _ProbeContext:
        logging.getLogger("app.modules.browser_runtime.launcher").warning(
            "Camoucat LeakWarning: %s", "Canvas and WebGL readback return random data."
        )
        return _ProbeContext(noisy=True)

    launcher.context_factory = noisy_context
    profile_id = make_profile(ready)

    assert tool.main(["--profile", str(profile_id), "--launches", "2"], app=ready) == 0

    report = json.loads(capsys.readouterr().out)
    assert launcher.calls_count == 2
    assert report["canvas_stable"] is False
    assert report["canvas_same_across_launches"] is False
    assert report["leak_warnings"] == ["Canvas and WebGL readback return random data."]


def test_no_automatic_muse_login_runs_and_no_secret_is_printed(
    ready: FastAPI,
    launcher: FakeLauncher,
    http_proxy_port: int,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from app.modules.browser_runtime import service

    hooks: list[int] = []
    unregister = service.register_after_open(lambda _app, pid: hooks.append(pid))
    try:
        launcher.context_factory = lambda: _ProbeContext(noisy=False)
        proxy_id = add_proxy(
            ready, "127.0.0.1", http_proxy_port, username="nguoi-dung", password="mat-khau-proxy"
        )
        profile_id = make_profile(ready, proxy_id=proxy_id)

        assert tool.main(["--profile", str(profile_id)], app=ready) == 0
    finally:
        unregister()

    out = capsys.readouterr().out
    assert hooks == []
    assert "mat-khau-proxy" not in out and "nguoi-dung" not in out


def test_a_missing_profile_or_a_failed_open_exits_with_1(
    ready: FastAPI, launcher: FakeLauncher, capsys: pytest.CaptureFixture[str]
) -> None:
    assert tool.main(["--profile", "999"], app=ready) == 1
    assert "Lỗi: Profile không còn" in capsys.readouterr().err

    launcher.fail_when = lambda _options: RuntimeError("đang dùng thư mục dữ liệu")
    profile_id = make_profile(ready)
    assert tool.main(["--profile", str(profile_id)], app=ready) == 1
    assert "Lỗi:" in capsys.readouterr().err


def test_launches_must_be_one_or_two(ready: FastAPI) -> None:
    with pytest.raises(SystemExit) as stopped:
        tool.main(["--profile", "1", "--launches", "3"], app=ready)

    assert stopped.value.code == 2
