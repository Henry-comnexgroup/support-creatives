"""The "Xem màn hình" panel and screen.png, through the real runtime with a fake launcher."""

import tempfile
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.integration.browser_runtime.conftest import wait_until
from tests.integration.browser_runtime.test_routes import (  # noqa: F401 - `ready` is a fixture
    HX,
    profile,
    ready,
    settled,
    state,
)
from tests.support.browser import PNG_1X1, FakeLauncher


@pytest.fixture
def web(ready: FastAPI, client: TestClient) -> TestClient:  # noqa: F811
    return client


def open_profile(web: TestClient, app: FastAPI, name: str = "Máy 1") -> int:
    pid = profile(app, name)
    web.post(f"/browser/{pid}/open", headers=HX)
    settled(app, pid)
    assert state(app, pid).state == "running"
    return pid


def files(*roots: Path) -> set[Path]:
    return {p for root in roots for p in root.rglob("*") if p.is_file()}


def test_screen_png_of_a_running_profile_is_the_handles_png_and_not_cached(
    web: TestClient, runtime_app: FastAPI
) -> None:
    pid = open_profile(web, runtime_app)
    response = web.get(f"/browser/{pid}/screen.png")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert response.headers["cache-control"] == "no-store"
    assert response.content == PNG_1X1


def test_screen_png_is_404_when_not_running_or_unknown_or_closed(
    web: TestClient, runtime_app: FastAPI
) -> None:
    pid = profile(runtime_app)
    assert web.get(f"/browser/{pid}/screen.png").status_code == 404  # never opened
    assert web.get("/browser/9999/screen.png").status_code == 404
    web.post(f"/browser/{pid}/open", headers=HX)
    settled(runtime_app, pid)
    web.post(f"/browser/{pid}/close", headers=HX)
    wait_until(lambda: state(runtime_app, pid) is None)
    assert web.get(f"/browser/{pid}/screen.png").status_code == 404


def test_panel_shows_name_image_address_and_title(
    web: TestClient, runtime_app: FastAPI, launcher: FakeLauncher
) -> None:
    pid = open_profile(web, runtime_app, "Máy A")
    launcher.handles[0].url, launcher.handles[0].title = "https://example.com/a", "Trang thử"
    response = web.get(f"/browser/{pid}/screen", headers=HX)
    assert response.status_code == 200
    html = response.text
    assert "Máy A" in html and "Chụp lại" in html
    assert "https://example.com/a" in html and "Trang thử" in html
    assert f'src="/browser/{pid}/screen.png?t=' in html
    again = web.get(f"/browser/{pid}/screen", headers=HX).text
    assert again != html  # a new `t` each time, so the picture is taken again


def test_panel_of_a_profile_that_does_not_run_says_so(
    web: TestClient, runtime_app: FastAPI
) -> None:
    pid = profile(runtime_app)
    html = web.get(f"/browser/{pid}/screen", headers=HX).text
    assert "Trình duyệt của profile này không chạy" in html
    assert "screen.png" not in html
    assert web.get("/browser/9999/screen", headers=HX).status_code == 404


def test_row_has_the_view_button_only_while_running(web: TestClient, runtime_app: FastAPI) -> None:
    pid = profile(runtime_app)
    assert f"/browser/{pid}/screen" not in web.get("/profiles").text
    web.post(f"/browser/{pid}/open", headers=HX)
    settled(runtime_app, pid)
    assert f'hx-get="/browser/{pid}/screen"' in web.get(f"/browser/{pid}/cell", headers=HX).text


def test_without_browser_run_both_routes_are_403_and_nothing_starts(
    runtime_app: FastAPI, client_with: Callable[..., TestClient]
) -> None:
    pid = profile(runtime_app)
    viewer = client_with("profiles.view")
    assert viewer.get(f"/browser/{pid}/screen", headers=HX).status_code == 403
    assert viewer.get(f"/browser/{pid}/screen.png").status_code == 403
    assert not hasattr(runtime_app.state, "browser_runtime")


def test_no_picture_is_written_to_disk(
    web: TestClient, runtime_app: FastAPI, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp = tmp_path / "tmp"  # a private temp dir, so nothing else can add files to it
    tmp.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(tmp))
    pid = open_profile(web, runtime_app)
    data_dir = runtime_app.state.settings.data_dir
    before = files(data_dir, tmp)
    for _ in range(3):
        assert web.get(f"/browser/{pid}/screen.png").content == PNG_1X1
        assert web.get(f"/browser/{pid}/screen", headers=HX).status_code == 200
    assert files(data_dir, tmp) - before == set()
