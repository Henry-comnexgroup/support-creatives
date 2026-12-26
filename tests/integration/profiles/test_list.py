import re
from collections.abc import Callable
from html import unescape
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from jinja2 import FileSystemLoader

from app.modules.identity.models import User
from app.modules.profiles import service
from app.modules.profiles.service import RowExtension
from tests.conftest import MakeUser
from tests.integration.profiles.conftest import add_gmail, add_profile, add_proxy, link

HX = {"HX-Request": "true", "HX-Target": "profiles-table"}


def names(html: str) -> list[str]:
    return re.findall(r'data-profile-row="([^"]*)"', unescape(html))


def test_the_list_shows_what_each_profile_is(app: FastAPI, client: TestClient) -> None:
    with app.state.sessionmaker() as db:
        proxy = add_proxy(
            db, "proxy.example.com", name="Proxy Hà Nội", status="ok", country_code="VN"
        )
        profile = add_profile(
            db,
            "Máy bán hàng",
            notes="Dùng cho Shopee",
            os="macos",
            screen_width=1440,
            screen_height=900,
            cpu_cores=8,
            user_agent="Mozilla/5.0 (Macintosh) Firefox/146.0",
            gpu_renderer="Apple M1",
            proxy_id=proxy.id,
        )
        for email in ("b@gmail.com", "a@gmail.com", "c@gmail.com"):
            link(db, profile, add_gmail(db, email))

    html = unescape(client.get("/profiles").text)

    assert "Máy bán hàng" in html and "Dùng cho Shopee" in html
    assert "macOS · 1440\u00d7900 · 8 nhân" in html
    assert "Mozilla/5.0 (Macintosh) Firefox/146.0" in html and "Apple M1" in html  # the tooltip
    assert "Proxy Hà Nội" in html and "VN" in html and "Hoạt động" in html
    assert "a@gmail.com" in html and "+2" in html
    assert "b@gmail.com" in html and "c@gmail.com" in html  # all of them, in the tooltip
    assert "Chưa mở" in html


def test_a_profile_without_a_proxy_has_an_amber_pill(app: FastAPI, client: TestClient) -> None:
    with app.state.sessionmaker() as db:
        add_profile(db, "Trơn")

    html = client.get("/profiles").text

    assert re.search(r'<span class="pill amber">Chưa có proxy</span>', html)


def test_a_fingerprint_missing_its_numbers_still_shows_the_system(
    app: FastAPI, client: TestClient
) -> None:
    with app.state.sessionmaker() as db:
        add_profile(db, "Thiếu số", os="linux")

    html = client.get("/profiles").text

    assert "Linux" in html and "\u00d7" not in html and "nhân" not in html


def test_the_last_opening_is_shown_when_there_is_one(app: FastAPI, client: TestClient) -> None:
    with app.state.sessionmaker() as db:
        profile = add_profile(db, "Đã mở")
        service.mark_opened(db, profile.id)

    html = client.get("/profiles").text

    assert "Chưa mở" not in html and re.search(r"\d\d/\d\d/20\d\d", html)


def test_search_and_filters_come_from_the_address(app: FastAPI, client: TestClient) -> None:
    with app.state.sessionmaker() as db:
        proxy = add_proxy(db, status="error")
        add_profile(db, "Đỗ Văn", os="windows", proxy_id=proxy.id)
        add_profile(db, "Máy Mac", os="macos")

    assert names(client.get("/profiles?q=do+van").text) == ["Đỗ Văn"]
    assert names(client.get("/profiles?os=macos").text) == ["Máy Mac"]
    assert names(client.get("/profiles?proxy=none").text) == ["Máy Mac"]
    assert names(client.get("/profiles?proxy=error").text) == ["Đỗ Văn"]
    assert names(client.get("/profiles?proxy=has").text) == ["Đỗ Văn"]
    assert "Chưa có profile nào khớp" in client.get("/profiles?q=khong+co").text


def test_the_search_box_and_selects_keep_what_was_asked(client: TestClient) -> None:
    html = client.get("/profiles?q=abc&os=linux&proxy=error").text

    assert 'value="abc"' in html
    assert re.search(r'<option value="linux" selected>', html)
    assert re.search(r'<option value="error" selected>', html)


def test_fifty_rows_per_page(app: FastAPI, client: TestClient) -> None:
    with app.state.sessionmaker() as db:
        for n in range(51):
            add_profile(db, f"Máy {n:02d}")

    assert len(names(client.get("/profiles").text)) == 50
    assert len(names(client.get("/profiles?page=2").text)) == 1


def test_htmx_returns_only_the_table_and_its_count(app: FastAPI, client: TestClient) -> None:
    with app.state.sessionmaker() as db:
        add_profile(db, "Một")
        add_profile(db, "Hai")

    response = client.get("/profiles", headers=HX)

    assert "<html" not in response.text and 'data-total="2"' in response.text
    assert "<table" in response.text


def test_the_menu_entry_is_first_in_the_main_group(client: TestClient) -> None:
    html = client.get("/profiles").text

    links = re.findall(r'<a class="row[^"]*" href="(/[a-z]*)"', html.split("sb-nav", 1)[1])
    assert links[:3] == ["/profiles", "/proxies", "/gmail"]


def test_people_without_profiles_view_see_no_menu_and_get_403(
    client_with: Callable[..., TestClient],
) -> None:
    nobody = client_with()

    assert nobody.get("/profiles").status_code == 403
    assert 'href="/profiles"' not in nobody.get("/").text


def test_a_member_no_longer_gets_the_page_by_default(
    make_user: MakeUser, client_as: Callable[[User], TestClient]
) -> None:
    member = client_as(make_user(roles=("member",)))

    assert member.get("/profiles").status_code == 403  # D27


# ---------- home page ----------


def test_the_home_page_goes_to_profiles_for_whoever_may_view_them(
    client: TestClient, client_with: Callable[..., TestClient]
) -> None:
    response = client.get("/", follow_redirects=False)

    assert response.status_code == 302 and response.headers["location"] == "/profiles"
    reader = client_with("profiles.view")
    assert reader.get("/", follow_redirects=False).headers["location"] == "/profiles"


def test_everyone_else_sees_a_home_page_that_points_at_the_menu(
    client_with: Callable[..., TestClient],
) -> None:
    response = client_with().get("/", follow_redirects=False)

    assert response.status_code == 200
    assert "Chọn một mục ở menu bên trái" in response.text
    assert "Chưa có module nào" not in response.text


# ---------- what browser-runtime plugs in ----------


@pytest.fixture
def extension(app: FastAPI, tmp_path: Path) -> object:
    folder = tmp_path / "templates" / "probe"
    folder.mkdir(parents=True)
    (folder / "_cell.html").write_text(
        '<span data-ext-cell="{{ row.profile.name }}">{{ row.emails | length }} mail</span>'
    )
    (folder / "_actions.html").write_text('<i data-ext-action="{{ row.profile.id }}"></i>')
    (folder / "_bulk.html").write_text('<i data-ext-bulk="yes"></i>')
    app.state.templates.env.loader.loaders.append(FileSystemLoader(tmp_path / "templates"))
    undo = service.register_row_extension(
        RowExtension(
            "Trình duyệt thử", "probe/_cell.html", "probe/_actions.html", "probe/_bulk.html"
        )
    )
    yield undo
    undo()


def test_a_registered_extension_adds_a_column_to_every_row(
    app: FastAPI, client: TestClient, extension: object
) -> None:
    with app.state.sessionmaker() as db:
        profile = add_profile(db, "Có phần gắn")
        link(db, profile, add_gmail(db))

    html = client.get("/profiles").text

    assert "Trình duyệt thử" in html
    assert 'data-ext-cell="Có phần gắn">1 mail<' in html
    assert f'data-ext-action="{profile.id}"' in html


def test_without_an_extension_the_table_has_no_extra_column(
    app: FastAPI, client: TestClient
) -> None:
    with app.state.sessionmaker() as db:
        add_profile(db, "Trơn")

    html = client.get("/profiles").text

    assert "Trình duyệt thử" not in html and "data-ext-cell" not in html


# ----- antidetect-audit T7: a profile that is not Linux gets canvas noise -----

NOISE_HINT = "canvas bị nhiễu ngẫu nhiên. Tạo lại fingerprint Linux để hết."


def test_a_profile_faking_another_system_warns_about_canvas_noise(
    app: FastAPI, client: TestClient
) -> None:
    with app.state.sessionmaker() as db:
        add_profile(db, "Máy Windows", os="windows")
        add_profile(db, "Máy Mac", os="macos")
        add_profile(db, "Máy Linux", os="linux")

    html = unescape(client.get("/profiles").text)
    rows = {
        name: row
        for name, row in re.findall(r'data-profile-row="([^"]*)"(.*?)</tr>', html, flags=re.S)
    }

    assert f"Profile giả Windows trên máy Linux: {NOISE_HINT}" in rows["Máy Windows"]
    assert f"Profile giả macOS trên máy Linux: {NOISE_HINT}" in rows["Máy Mac"]
    assert "Canvas nhiễu" in rows["Máy Windows"] and "Canvas nhiễu" in rows["Máy Mac"]
    assert "Canvas nhiễu" not in rows["Máy Linux"] and NOISE_HINT not in rows["Máy Linux"]
