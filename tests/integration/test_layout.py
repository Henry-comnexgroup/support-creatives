import re
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.nav import NavItem

EXTERNAL = re.compile(r"""(?:src|href|action)\s*=\s*["'](?:https?:)?//""", re.I)
CSS = Path(__file__).resolve().parents[2] / "app" / "web" / "static" / "css" / "app.css"


def test_home_renders_the_shell_in_vietnamese(client: TestClient) -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    html = response.text
    assert '<html lang="vi">' in html
    assert '<span class="sb-logo" aria-hidden="true">SC</span>' in html
    assert "Support Creatives" in html
    assert "Chưa có module nào" in html


def test_pages_load_nothing_from_other_hosts(client: TestClient) -> None:
    html = client.get("/").text

    assert EXTERNAL.findall(html) == []
    assert "http" not in CSS.read_text(encoding="utf-8")


def test_static_links_carry_the_version_for_cache_busting(client: TestClient) -> None:
    html = client.get("/").text

    assert re.search(r'href="/static/css/app\.css\?v=[\d.]+"', html)
    assert re.search(r'src="/static/js/htmx\.min\.js\?v=[\d.]+"', html)


def test_registered_nav_items_show_in_their_sections(app: FastAPI) -> None:
    app.state.nav.register(NavItem("Proxy", "/proxies", "globe", order=20))
    app.state.nav.register(NavItem("Profile", "/profiles", "app-window", order=10))
    app.state.nav.register(NavItem("Tài khoản", "/users", "users", section="admin"))

    with TestClient(app) as client:
        html = client.get("/").text

    assert html.index("Profile") < html.index("Proxy") < html.index("Quản trị")
    assert html.index("Quản trị") < html.index("Tài khoản")
    assert 'href="/proxies"' in html


def test_user_footer_only_renders_with_a_current_user(client: TestClient) -> None:
    assert "sb-foot" not in client.get("/").text
