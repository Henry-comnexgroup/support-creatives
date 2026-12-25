import re
from collections.abc import Callable
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.nav import NavItem

EXTERNAL = re.compile(r"""(?:src|href|action)\s*=\s*["'](?:https?:)?//""", re.I)
CSS = Path(__file__).resolve().parents[2] / "app" / "web" / "static" / "css" / "app.css"


def test_home_renders_the_shell_in_vietnamese(client_with: Callable[..., TestClient]) -> None:
    response = client_with().get("/")  # someone without profiles.view: the home page itself

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    html = response.text
    assert '<html lang="vi">' in html
    assert '<span class="sb-logo" aria-hidden="true">SC</span>' in html
    assert "Support Creatives" in html
    assert "Chọn một mục ở menu bên trái" in html


def test_pages_load_nothing_from_other_hosts(client: TestClient) -> None:
    html = client.get("/").text

    assert EXTERNAL.findall(html) == []
    assert "http" not in CSS.read_text(encoding="utf-8")


def test_static_links_carry_the_version_for_cache_busting(client: TestClient) -> None:
    html = client.get("/").text

    assert re.search(r'href="/static/css/app\.css\?v=[\d.]+"', html)
    assert re.search(r'src="/static/js/htmx\.min\.js\?v=[\d.]+"', html)


def test_registered_nav_items_show_in_their_sections(app: FastAPI, client: TestClient) -> None:
    app.state.nav.register(NavItem("Mục thử hai", "/thu-hai", "globe", order=2))
    app.state.nav.register(NavItem("Mục thử một", "/thu-mot", "app-window", order=1))
    app.state.nav.register(NavItem("Thử nghiệm", "/thu-nghiem", "users", section="admin"))

    html = client.get("/").text

    assert html.index("Mục thử một") < html.index("Mục thử hai") < html.index(">Quản trị<")
    assert html.index(">Quản trị<") < html.index("Thử nghiệm")
    assert 'href="/thu-hai"' in html


def test_user_footer_shows_the_logged_in_admin(client: TestClient) -> None:
    html = client.get("/").text

    assert '<span class="av">QV</span>' in html
    assert "Quản Trị Viên" in html
