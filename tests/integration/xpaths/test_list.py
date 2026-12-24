import re
from collections.abc import Callable

from fastapi import FastAPI
from fastapi.testclient import TestClient
from markupsafe import escape
from sqlalchemy import text

from app.modules.identity.models import User
from tests.conftest import MakeUser
from tests.integration.xpaths.conftest import EMAIL_INPUT, add_xpath

HX_TABLE = {"HX-Request": "true", "HX-Target": "xpaths-table"}


def rows(html: str) -> list[str]:
    return re.findall(r'data-xpath-row="([^"]+)"', html)


def test_the_list_is_sorted_by_code_and_shows_value_and_description(
    app: FastAPI, client: TestClient, admin: User
) -> None:
    add_xpath(app, admin, "youtube.studio.upload", "//ytcp-button[@id='upload']", "Nút Tải lên")
    add_xpath(app, admin, "gmail.login.email_input", EMAIL_INPUT, "Ô nhập địa chỉ email")

    html = client.get("/xpaths").text

    assert rows(html) == ["gmail.login.email_input", "youtube.studio.upload"]
    assert "Ô nhập địa chỉ email" in html and "Nút Tải lên" in html
    assert str(escape(EMAIL_INPUT)) in html
    assert 'href="/xpaths"' in html


def test_every_code_has_a_copy_button(app: FastAPI, client: TestClient, admin: User) -> None:
    xpath_id = add_xpath(app, admin)

    html = client.get("/xpaths").text

    assert f'id="xpath-code-{xpath_id}"' in html and f'data-copy="#xpath-code-{xpath_id}"' in html


def test_a_long_value_is_cut_in_the_cell_and_whole_in_the_tooltip(
    app: FastAPI, client: TestClient, admin: User
) -> None:
    value = "//div[@class='" + "y" * 150 + "']"
    add_xpath(app, admin, "gmail.long.one", value)

    html = client.get("/xpaths").text

    assert f'title="{escape(value)}"' in html
    assert html.count("y" * 150) == 1  # only in the tooltip: the cell shows a shortened copy


def test_shows_who_changed_it_last_and_a_dash_for_someone_removed(
    app: FastAPI, client: TestClient, admin: User, make_user: MakeUser
) -> None:
    leaver = make_user(name="Đã Nghỉ Việc", roles=("admin",))
    add_xpath(app, admin, "gmail.by.admin")
    add_xpath(app, leaver, "gmail.by.leaver")
    with app.state.sessionmaker() as db:
        db.execute(text("DELETE FROM users WHERE id = :id"), {"id": leaver.id})
        db.commit()

    html = client.get("/xpaths").text

    by_admin = html.split('data-xpath-row="gmail.by.admin"')[1].split("</tr>")[0]
    by_leaver = html.split('data-xpath-row="gmail.by.leaver"')[1].split("</tr>")[0]
    assert "Quản Trị Viên" in by_admin and "Đã Nghỉ Việc" not in by_leaver
    assert '<small class="sub">—</small>' in by_leaver


def test_search_and_group_filter(app: FastAPI, client: TestClient, admin: User) -> None:
    add_xpath(app, admin, "gmail.login.email_input", EMAIL_INPUT, "Ô nhập địa chỉ email")
    add_xpath(app, admin, "gmail.login.next", "//button", "")
    add_xpath(app, admin, "youtube.studio.upload", "//ytcp-button", "Nút Tải lên")

    assert rows(client.get("/xpaths?q=dia chi").text) == ["gmail.login.email_input"]
    assert rows(client.get("/xpaths?q=TAI LEN").text) == ["youtube.studio.upload"]
    assert rows(client.get("/xpaths?group=youtube").text) == ["youtube.studio.upload"]
    assert len(rows(client.get("/xpaths?group=gmail").text)) == 2
    assert rows(client.get("/xpaths?group=gmail&q=next").text) == ["gmail.login.next"]
    page = client.get("/xpaths").text
    assert '<option value="gmail">gmail</option>' in page
    assert '<option value="youtube">youtube</option>' in page
    assert "Chưa có XPath nào khớp bộ lọc." in client.get("/xpaths?q=khong-co").text


def test_fifty_rows_per_page(app: FastAPI, client: TestClient, admin: User) -> None:
    for i in range(60):
        add_xpath(app, admin, f"gmail.step.n{i:02d}")

    assert len(rows(client.get("/xpaths").text)) == 50
    assert len(rows(client.get("/xpaths?page=2").text)) == 10


def test_htmx_returns_only_the_table_and_its_count(
    app: FastAPI, client: TestClient, admin: User
) -> None:
    add_xpath(app, admin, "gmail.one.a")
    add_xpath(app, admin, "gmail.two.b")

    html = client.get("/xpaths", headers=HX_TABLE).text

    assert "<html" not in html and len(rows(html)) == 2
    assert '<p class="tbl-meta" data-total="2">2 XPath</p>' in html


def test_members_see_neither_the_menu_nor_the_page(
    make_user: MakeUser, client_as: Callable[[User], TestClient]
) -> None:
    member = client_as(make_user(roles=("member",)))

    assert member.get("/xpaths").status_code == 403
    assert 'href="/xpaths"' not in member.get("/").text


def test_admin_menu_has_xpath_under_administration(client: TestClient) -> None:
    html = client.get("/").text

    admin_part = html.split("Quản trị", 1)[1]
    assert 'href="/xpaths"' in admin_part and 'href="/users"' in admin_part


def test_someone_given_only_xpaths_view_can_read_but_has_no_buttons(
    app: FastAPI, admin: User, client_with: Callable[..., TestClient]
) -> None:
    add_xpath(app, admin)
    reader = client_with("xpaths.view")

    page = reader.get("/xpaths")

    assert page.status_code == 200 and rows(page.text) == ["gmail.login.email_input"]
    assert 'href="/xpaths"' in reader.get("/").text
    assert "add-xpath" not in page.text and not re.search(r"/xpaths/\d+/(edit|delete)", page.text)
