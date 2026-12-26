"""/sniff routes and the "Sniff" column, through the real runtime with a fake launcher."""

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.modules.sniffing import filesize
from tests.integration.browser_runtime.test_routes import profile, settled
from tests.integration.sniffing.conftest import wait_until
from tests.integration.sniffing.test_service import context_closed, fetch, websocket_frames
from tests.support.browser import FakeLauncher

HX = {"HX-Request": "true"}


def open_running(web: TestClient, app: FastAPI, name: str = "Máy 1") -> int:
    pid = profile(app, name)
    web.post(f"/browser/{pid}/open", headers=HX)
    settled(app, pid)
    return pid


def toast(response) -> dict:
    return json.loads(response.headers["HX-Trigger"])["sc:toast"]


def test_idle_cell_is_a_dash_and_creates_nothing(client: TestClient, ready: FastAPI) -> None:
    pid = profile(ready)
    html = client.get(f"/sniff/{pid}/cell", headers=HX).text
    assert "—" in html and "every 2s" not in html
    assert not hasattr(ready.state, "sniff_manager")  # drawing the table starts nothing


def test_buttons_follow_the_browser_and_the_recording(
    client: TestClient, ready: FastAPI, launcher: FakeLauncher
) -> None:
    pid = profile(ready)
    assert f"/sniff/{pid}/start" not in client.get(f"/sniff/{pid}/cell", headers=HX).text
    client.post(f"/browser/{pid}/open", headers=HX)
    settled(ready, pid)
    html = client.get(f"/sniff/{pid}/cell", headers=HX).text
    assert f"/sniff/{pid}/start" in html and 'hx-swap-oob="true"' in html
    assert 'aria-label="Bắt đầu Sniff Máy 1. ' in html  # polling must not blank the name
    hint = "WebSocket đã mở trước khi bấm sẽ không ghi được, bấm xong hãy tải lại trang (F5)."
    assert f'title="Bắt đầu Sniff Máy 1. {hint}"' in html

    started = client.post(f"/sniff/{pid}/start", headers=HX)
    assert started.status_code == 200 and "Đang ghi" in started.text
    assert 'hx-trigger="every 2s, browserChanged from:body"' in started.text
    assert f"/sniff/{pid}/stop" in started.text and f"/sniff/{pid}/start" not in started.text

    fetch(ready, launcher, "https://x.com/a")
    wait_until(lambda: "1 request" in client.get(f"/sniff/{pid}/cell", headers=HX).text)
    assert client.get("/sniff/count", headers=HX).text.count("1 đang sniff") == 1

    stopped = client.post(f"/sniff/{pid}/stop", headers=HX)
    assert "Đã lưu" in stopped.text and ".jsonl" in stopped.text and "every 2s" not in stopped.text
    assert f"/sniff/{pid}/start" in stopped.text  # the browser still runs: record again
    assert "0 đang sniff" in client.get("/sniff/count", headers=HX).text


def test_start_without_a_running_browser_toasts_an_error(
    client: TestClient, ready: FastAPI
) -> None:
    pid = profile(ready)
    response = client.post(f"/sniff/{pid}/start", headers=HX)
    assert response.status_code == 200
    assert toast(response) == {
        "message": "Trình duyệt chưa chạy, mở trình duyệt trước",
        "tone": "error",
    }


def test_second_start_and_stop_without_recording_toast(client: TestClient, ready: FastAPI) -> None:
    pid = open_running(client, ready)
    assert "tone" not in client.post(f"/sniff/{pid}/start", headers=HX).headers.get(
        "HX-Trigger", ""
    )
    assert "Đang sniff rồi" in toast(client.post(f"/sniff/{pid}/start", headers=HX))["message"]
    client.post(f"/sniff/{pid}/stop", headers=HX)
    assert toast(client.post(f"/sniff/{pid}/stop", headers=HX))["tone"] == "info"


def test_unknown_profile_is_404(client: TestClient, ready: FastAPI) -> None:
    assert client.post("/sniff/999/start", headers=HX).status_code == 404
    assert client.post("/sniff/999/stop", headers=HX).status_code == 404


def test_closing_the_browser_while_recording_asks_first_and_ends_the_recording(
    client: TestClient, ready: FastAPI, launcher: FakeLauncher
) -> None:
    pid = open_running(client, ready)
    assert "hx-confirm" not in client.get(f"/browser/{pid}/cell", headers=HX).text
    client.post(f"/sniff/{pid}/start", headers=HX)
    html = client.get(f"/browser/{pid}/cell", headers=HX).text
    assert "hx-confirm" in html and "dừng và lưu file" in html

    client.post(f"/browser/{pid}/close", headers=HX)
    launcher.handles[0].simulate_closed()
    context_closed(ready, launcher)
    wait_until(lambda: "Đã lưu" in client.get(f"/sniff/{pid}/cell", headers=HX).text)
    assert f"/sniff/{pid}/start" not in client.get(f"/sniff/{pid}/cell", headers=HX).text


def test_browser_cell_tells_the_other_columns_when_it_settles(
    client: TestClient, ready: FastAPI, launcher: FakeLauncher
) -> None:
    launcher.delay = 0.3
    pid = profile(ready)
    client.post(f"/browser/{pid}/open", headers=HX)
    assert "HX-Trigger" not in client.get(f"/browser/{pid}/cell", headers=HX).headers  # starting
    settled(ready, pid)
    assert client.get(f"/browser/{pid}/cell", headers=HX).headers["HX-Trigger"] == "browserChanged"


def test_without_the_permission_the_routes_are_403_and_the_cell_is_a_dash(
    ready: FastAPI, client_with
) -> None:
    pid = profile(ready)
    member = client_with("profiles.view", "browser.run", "sniffing.download")
    for method, path in (
        ("post", f"/sniff/{pid}/start"),
        ("post", f"/sniff/{pid}/stop"),
        ("get", f"/sniff/{pid}/cell"),
        ("get", "/sniff/count"),
    ):
        assert getattr(member, method)(path, headers=HX).status_code == 403
    page = member.get("/profiles").text
    assert "Sniff" in page and f"/sniff/{pid}/start" not in page


def test_the_profile_table_has_a_sniff_column(client: TestClient, ready: FastAPI) -> None:
    pid = open_running(client, ready)
    page = client.get("/profiles").text
    assert "<th" in page and "Sniff" in page
    assert f'id="sniff-cell-{pid}"' in page and f"/sniff/{pid}/start" in page
    assert 'id="sniff-count"' in page


@pytest.mark.parametrize(
    ("value", "text"),
    [
        (0, "0 B"),
        (None, "0 B"),
        (900, "900 B"),
        (1536, "1,5 KB"),
        (1_258_291, "1,2 MB"),
        (5 * 1024**3, "5,0 GB"),
    ],
)
def test_filesize(value: int | None, text: str) -> None:
    assert filesize(value) == text


def test_start_and_stop_also_refresh_the_browser_close_button(
    client: TestClient, ready: FastAPI
) -> None:
    pid = open_running(client, ready)
    started = client.post(f"/sniff/{pid}/start", headers=HX).text
    assert f'id="browser-actions-{pid}"' in started and "hx-confirm" in started
    stopped = client.post(f"/sniff/{pid}/stop", headers=HX).text
    assert f'id="browser-actions-{pid}"' in stopped and "hx-confirm" not in stopped


def test_cell_counts_websocket_frames_only_when_there_are_some(
    client: TestClient, ready: FastAPI, launcher: FakeLauncher
) -> None:
    pid = open_running(client, ready)
    client.post(f"/sniff/{pid}/start", headers=HX)
    fetch(ready, launcher, "https://x.com/a")
    wait_until(lambda: "1 request" in client.get(f"/sniff/{pid}/cell", headers=HX).text)
    assert "frame WS" not in client.get(f"/sniff/{pid}/cell", headers=HX).text

    websocket_frames(ready, launcher, 340)
    wait_until(lambda: "340 frame WS" in client.get(f"/sniff/{pid}/cell", headers=HX).text)
    assert "2 request · 340 frame WS · " in client.get(f"/sniff/{pid}/cell", headers=HX).text

    stopped = client.post(f"/sniff/{pid}/stop", headers=HX)
    assert "Đã lưu" in stopped.text and "2 request · 340 frame WS" in stopped.text
