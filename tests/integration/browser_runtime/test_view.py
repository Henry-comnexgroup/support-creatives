"""D37: "Xem và thao tác": the full-page stream view and its button on a profile row."""

from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.conftest import create_user
from tests.integration.browser_runtime.conftest import wait_until
from tests.integration.browser_runtime.test_routes import HX, profile
from tests.integration.browser_runtime.test_routes import ready as ready
from tests.unit.browser_runtime.test_runtime import FakeDisplays


def test_the_view_page_draws_the_stream_with_novnc(app: FastAPI, client: TestClient) -> None:
    pid = profile(app)
    app.state.browser_runtime = SimpleNamespace(stream_port=lambda _pid: 5901)

    response = client.get(f"/browser/{pid}/view")

    assert response.status_code == 200
    html = response.text
    assert f'data-stream-url="/browser/{pid}/stream"' in html
    assert "js/browser-view.js" in html and 'type="module"' in html
    assert 'data-state="connecting"' in html and "Đang kết nối…" in html
    assert "data-off" not in html
    assert "Việc tự động" in html  # the warning that automation may run in that browser


def test_without_a_stream_the_view_says_the_browser_is_not_open(
    app: FastAPI, client: TestClient
) -> None:
    pid = profile(app)

    html = client.get(f"/browser/{pid}/view").text

    assert "Trình duyệt chưa mở" in html and "data-off" in html


def test_the_view_needs_browser_run(app: FastAPI, client_as) -> None:
    pid = profile(app)
    member = create_user(app)

    assert client_as(member).get(f"/browser/{pid}/view").status_code == 403


def test_the_view_of_an_unknown_profile_is_404(app: FastAPI, client: TestClient) -> None:
    assert client.get("/browser/999999/view").status_code == 404


def _open(ready: FastAPI, web: TestClient) -> int:
    pid = profile(ready)
    assert web.post(f"/browser/{pid}/open", headers=HX).status_code == 200
    wait_until(lambda: ready.state.browser_runtime.status(pid).state == "running")
    return pid


def test_a_running_stream_profile_has_the_view_button(ready: FastAPI, client: TestClient) -> None:
    ready.state.settings = ready.state.settings.model_copy(update={"browser_display": "stream"})
    ready.state.stream_displays_factory = FakeDisplays
    pid = _open(ready, client)

    html = client.get(f"/browser/{pid}/cell", headers=HX).text

    assert f'href="/browser/{pid}/view" target="_blank" rel="noopener"' in html
    assert 'aria-label="Xem và thao tác Máy 1"' in html


def test_without_stream_a_running_profile_has_no_view_button(
    ready: FastAPI, client: TestClient
) -> None:
    pid = _open(ready, client)

    html = client.get(f"/browser/{pid}/cell", headers=HX).text

    assert "Xem màn hình Máy 1" in html
    assert "/view" not in html
