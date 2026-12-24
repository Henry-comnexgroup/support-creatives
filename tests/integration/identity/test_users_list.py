import re
from collections.abc import Callable

from fastapi.testclient import TestClient

from app.modules.identity.models import User
from tests.conftest import MakeUser


def rows(html: str) -> list[str]:
    return re.findall(r"data-user-row=\"([^\"]+)\"", html)


def test_admin_sees_the_users_page_and_menu(client: TestClient, make_user: MakeUser) -> None:
    make_user("an.vo@example.com", name="Võ Thành An")

    response = client.get("/users")

    assert response.status_code == 200
    assert 'href="/users"' in response.text
    assert "an.vo@example.com" in rows(response.text)


def test_search_ignores_case_and_accents(client: TestClient, make_user: MakeUser) -> None:
    make_user("vo@example.com", name="Võ Thành An")
    make_user("do@example.com", name="Đỗ Ngọc Ân")
    make_user("linh@example.com", name="Lê Thị Linh")

    assert rows(client.get("/users?q=ngoc an").text) == ["do@example.com"]  # no accents typed
    assert rows(client.get("/users?q=THÀNH").text) == ["vo@example.com"]  # upper case, accented
    assert rows(client.get("/users?q=ĐỖ").text) == ["do@example.com"]
    assert rows(client.get("/users?q=LINH@").text) == ["linh@example.com"]


def test_filters_by_status_and_role(client: TestClient, make_user: MakeUser) -> None:
    make_user("khoa@example.com", is_active=False)
    make_user("member@example.com")

    assert rows(client.get("/users?status=locked").text) == ["khoa@example.com"]
    assert rows(client.get("/users?role=admin").text) == ["admin@example.com"]
    assert "member@example.com" in rows(client.get("/users?role=member").text)


def test_fifty_rows_per_page(client: TestClient, make_user: MakeUser) -> None:
    for i in range(119):  # plus the logged-in admin = 120
        make_user(f"u{i:03}@example.com", name=f"Người {i:03}")

    page_one = client.get("/users").text
    page_three = client.get("/users?page=3").text

    assert len(rows(page_one)) == 50
    assert len(rows(page_three)) == 20
    assert "120 tài khoản" in page_one
    assert 'href="/users?page=2"' in page_one


def test_htmx_filter_returns_only_the_table(client: TestClient) -> None:
    response = client.get(
        "/users?q=admin", headers={"HX-Request": "true", "HX-Target": "users-table"}
    )

    assert "<html" not in response.text
    assert rows(response.text) == ["admin@example.com"]


def test_users_without_the_permission_see_neither_menu_nor_page(
    make_user: MakeUser, client_as: Callable[[User], TestClient]
) -> None:
    member = client_as(make_user())

    assert 'href="/users"' not in member.get("/").text
    assert member.get("/users").status_code == 403


def test_table_refresh_trigger_uses_a_name_htmx_can_parse(client: TestClient) -> None:
    html = client.get("/users").text

    # htmx's trigger tokenizer only accepts [_$a-zA-Z0-9] in event names
    assert 'hx-trigger="usersChanged from:body"' in html
