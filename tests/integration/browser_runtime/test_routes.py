"""/browser routes and the "Trình duyệt" column, through the real runtime with a fake launcher."""

import json
from collections.abc import Callable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import create_app
from app.modules.browser_runtime import service
from app.modules.profiles import service as profiles
from tests.conftest import create_user, login_as, make_settings
from tests.integration.browser_runtime.conftest import wait_until
from tests.integration.profiles.conftest import add_profile
from tests.integration.proxies.conftest import add_proxy
from tests.support.browser import FakeLauncher

HX = {"HX-Request": "true"}
PROXY_ERROR = "Proxy lỗi"


@pytest.fixture
def ready(runtime_app: FastAPI, ip_url: str) -> FastAPI:
    """Machine-IP and proxy checks go to the local echo server."""
    runtime_app.state.settings = runtime_app.state.settings.model_copy(
        update={"proxy_check_url": f"{ip_url}/ip", "proxy_check_timeout": 3}
    )
    return runtime_app


@pytest.fixture
def web(ready: FastAPI, client: TestClient) -> TestClient:
    return client


def profile(app: FastAPI, name: str = "Máy 1", **values: object) -> int:
    with app.state.sessionmaker() as db:
        return add_profile(db, name, **values).id


def state(app: FastAPI, profile_id: int):
    runtime = getattr(app.state, "browser_runtime", None)
    return runtime.status(profile_id) if runtime else None


def settled(app: FastAPI, profile_id: int) -> None:
    wait_until(lambda: state(app, profile_id).state not in ("starting", "stopping"))


def cell(web: TestClient, profile_id: int) -> str:
    response = web.get(f"/browser/{profile_id}/cell", headers=HX)
    assert response.status_code == 200
    return response.text


# ----- the cell -----


def test_idle_cell_is_a_dash_and_does_not_poll(web: TestClient, ready: FastAPI) -> None:
    pid = profile(ready)
    html = cell(web, pid)
    assert "—" in html and "hx-trigger" not in html
    assert not hasattr(ready.state, "browser_runtime")  # drawing the table starts nothing


def test_open_shows_starting_cell_that_polls_then_running_cell_that_does_not(
    web: TestClient, ready: FastAPI, launcher: FakeLauncher
) -> None:
    launcher.delay = 0.4
    pid = profile(ready)
    response = web.post(f"/browser/{pid}/open", headers=HX)
    assert response.status_code == 200
    assert "Đang mở…" in response.text
    assert f'hx-get="/browser/{pid}/cell"' in response.text
    assert 'hx-trigger="every 2s"' in response.text

    settled(ready, pid)
    html = cell(web, pid)
    assert "Đang chạy" in html and "hx-trigger" not in html
    assert "Quản Trị Viên" in html  # who opened it
    assert "IP máy" in html  # no proxy: opened through the machine's IP
    # the row's buttons come with the cell, out of band
    assert 'hx-swap-oob="true"' in html and f"/browser/{pid}/close" in html


def test_running_through_a_proxy_does_not_say_machine_ip(
    web: TestClient, ready: FastAPI, http_proxy_port: int
) -> None:
    proxy_id = add_proxy(ready, "127.0.0.1", http_proxy_port)
    pid = profile(ready, proxy_id=proxy_id)
    web.post(f"/browser/{pid}/open", headers=HX)
    settled(ready, pid)
    html = cell(web, pid)
    assert "Đang chạy" in html and "IP máy" not in html


def test_failed_cell_is_red_with_the_reason_in_title_and_offers_open_again(
    web: TestClient, ready: FastAPI
) -> None:
    proxy_id = add_proxy(ready, "127.0.0.1", 1)
    pid = profile(ready, proxy_id=proxy_id)
    web.post(f"/browser/{pid}/open", headers=HX)
    settled(ready, pid)
    reason = state(ready, pid).reason
    assert reason and reason.startswith(PROXY_ERROR)
    html = cell(web, pid)
    assert "Không mở được" in html and 'class="pill red"' in html
    assert f'title="{reason}"' in html and "hx-trigger" not in html
    assert f"/browser/{pid}/open" in html  # the buttons allow a retry


def test_close_shows_stopping_then_dash(
    web: TestClient, ready: FastAPI, launcher: FakeLauncher
) -> None:
    pid = profile(ready)
    web.post(f"/browser/{pid}/open", headers=HX)
    settled(ready, pid)
    response = web.post(f"/browser/{pid}/close", headers=HX)
    assert response.status_code == 200
    wait_until(lambda: state(ready, pid) is None)
    assert "—" in cell(web, pid)
    assert launcher.closed == 1


def test_open_while_busy_toasts_and_does_not_launch_twice(
    web: TestClient, ready: FastAPI, launcher: FakeLauncher
) -> None:
    launcher.delay = 0.4
    pid = profile(ready)
    web.post(f"/browser/{pid}/open", headers=HX)
    again = web.post(f"/browser/{pid}/open", headers=HX)
    assert json.loads(again.headers["HX-Trigger"])["sc:toast"]["message"] == "Profile đang mở"
    settled(ready, pid)
    assert launcher.calls_count == 1


def test_unknown_profile_is_404(web: TestClient) -> None:
    assert web.post("/browser/9999/open", headers=HX).status_code == 404
    assert web.get("/browser/9999/cell", headers=HX).status_code == 404


# ----- many -----


def test_open_many_queues_each_and_close_many_stops_each(
    web: TestClient, ready: FastAPI, launcher: FakeLauncher
) -> None:
    ids = [profile(ready, f"Máy {n}") for n in range(3)]
    response = web.post("/browser/open-many", data={"ids": ids}, headers=HX)
    assert response.status_code == 200
    assert "profilesChanged" in response.headers["HX-Trigger"]
    wait_until(lambda: all(state(ready, i) and state(ready, i).state == "running" for i in ids))
    assert launcher.calls_count == 3

    again = web.post("/browser/open-many", data={"ids": ids}, headers=HX)
    message = json.loads(again.headers["HX-Trigger"])["sc:toast"]["message"]
    assert "Bỏ qua 3" in message and launcher.calls_count == 3

    web.post("/browser/close-many", data={"ids": ids}, headers=HX)
    wait_until(lambda: all(state(ready, i) is None for i in ids))
    assert launcher.closed == 3


def test_many_without_a_selection_is_422(web: TestClient) -> None:
    assert web.post("/browser/open-many", headers=HX).status_code == 422
    assert web.post("/browser/close-many", headers=HX).status_code == 422


# ----- permission -----


def test_without_browser_run_every_post_is_403_and_the_column_stays(
    ready: FastAPI, client_with: Callable[..., TestClient]
) -> None:
    pid = profile(ready)
    viewer = client_with("profiles.view")
    for url in (
        f"/browser/{pid}/open",
        f"/browser/{pid}/close",
        "/browser/open-many",
        "/browser/close-many",
    ):
        assert viewer.post(url, data={"ids": [pid]}, headers=HX).status_code == 403
    assert not hasattr(ready.state, "browser_runtime")  # nothing started

    page = viewer.get("/profiles").text
    assert "Trình duyệt" in page and f"browser-cell-{pid}" in page
    assert f"/browser/{pid}/open" not in page


def test_with_browser_run_the_row_has_buttons_and_the_bulk_bar_has_the_count(
    ready: FastAPI, web: TestClient
) -> None:
    pid = profile(ready)
    page = web.get("/profiles").text
    assert f"/browser/{pid}/open" in page
    assert 'id="bulk-browser-open"' in page and 'id="bulk-browser-close"' in page
    assert "0 trình duyệt đang chạy" in page


def test_running_count_follows_the_runtime(web: TestClient, ready: FastAPI) -> None:
    ids = [profile(ready, f"Máy {n}") for n in range(2)]
    web.post("/browser/open-many", data={"ids": ids}, headers=HX)
    wait_until(lambda: len(ready.state.browser_runtime.running_ids()) == 2)
    assert "2 trình duyệt đang chạy" in web.get("/browser/count", headers=HX).text
    assert "2 trình duyệt đang chạy" in web.get("/profiles").text


# ----- one column per process -----


def test_two_more_apps_still_give_one_column(tmp_path_factory, migrated_db_template) -> None:
    apps = [
        create_app(make_settings(tmp_path_factory.mktemp(f"app{n}"), migrated_db_template))
        for n in range(2)
    ]
    ours = [e for e in profiles.row_extensions() if e.header == "Trình duyệt"]
    assert len(ours) == 1
    for app in apps:
        admin = create_user(app, f"a{id(app)}@example.com", roles=("admin",))
        with TestClient(app) as web:
            login_as(app, web, admin)
            assert web.get("/profiles").text.count(">Trình duyệt<") == 1
    service.register_row_extension_once()
    assert len([e for e in profiles.row_extensions() if e.header == "Trình duyệt"]) == 1
