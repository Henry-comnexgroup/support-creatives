import json

from fastapi.testclient import TestClient

from app.web.toast import COOKIE


def test_every_page_has_the_panel_dialog_and_toast_region(client: TestClient) -> None:
    html = client.get("/").text

    for marker in ('id="panel"', 'id="panel-body"', 'id="confirm-dialog"', 'id="toasts"'):
        assert marker in html, marker
    assert "/static/js/app.js?v=" in html


def test_ui_kit_shows_the_interactive_examples(client: TestClient) -> None:
    html = client.get("/_ui").text

    for name in ("panel", "confirm", "toast", "user-menu"):
        assert f'data-ui="{name}"' in html, name
    assert 'hx-confirm="' in html
    assert "data-confirm=" in html


def test_panel_partial_is_a_fragment_with_a_title(client: TestClient) -> None:
    response = client.get("/_ui/panel-demo")

    assert response.status_code == 200
    assert "<html" not in response.text
    assert 'id="panel-title"' in response.text
    assert "data-panel-close" in response.text


def test_htmx_save_closes_the_panel_and_shows_a_toast(client: TestClient) -> None:
    response = client.post("/_ui/panel-demo")

    events = json.loads(response.headers["HX-Trigger"])
    assert events["sc:panel-close"] is True
    assert events["sc:toast"]["tone"] == "success"


def test_redirect_toast_shows_exactly_once(client: TestClient) -> None:
    redirect = client.post("/_ui/toast-demo", follow_redirects=False)

    assert redirect.status_code == 303
    assert redirect.headers["location"] == "/_ui"
    cookie = redirect.headers["set-cookie"]
    assert cookie.startswith(f"{COOKIE}=")
    assert "httponly" in cookie.lower()
    assert "samesite=lax" in cookie.lower()

    first = client.get("/_ui")
    assert "Đã lưu thay đổi (mẫu)." in first.text
    assert f"{COOKIE}=" in first.headers["set-cookie"]  # deleted on the way out

    assert "Đã lưu thay đổi (mẫu)." not in client.get("/_ui").text


def test_tampered_toast_cookie_shows_nothing(client: TestClient) -> None:
    client.cookies.set(COOKIE, "ZmFrZQ.deadbeef")

    assert '<div class="toast ' not in client.get("/").text
