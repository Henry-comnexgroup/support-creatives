import json
import re
from collections.abc import Callable

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.modules.identity.models import Role, User
from tests.conftest import MakeUser

HX = {"HX-Request": "true", "HX-Target": "panel-body"}


def role(app: FastAPI, key: str) -> Role | None:
    with app.state.sessionmaker() as db:
        found = db.scalar(select(Role).where(Role.key == key))
        if found is not None:
            _ = [p.key for p in found.permissions]
        return found


def rows(html: str) -> list[str]:
    return re.findall(r'data-role-row="([^"]+)"', html)


def toast(response) -> dict[str, str]:  # type: ignore[no-untyped-def]
    return json.loads(response.headers["HX-Trigger"])["sc:toast"]


def test_roles_page_lists_the_built_in_roles(client: TestClient, make_user: MakeUser) -> None:
    make_user(roles=("member",))

    html = client.get("/roles").text

    assert rows(html) == ["admin", "member"]
    assert "Toàn quyền" in html
    assert 'href="/roles"' in html


def test_create_a_role_and_give_it_to_a_member(
    app: FastAPI, client: TestClient, make_user: MakeUser, client_as: Callable[[User], TestClient]
) -> None:
    created = client.post(
        "/roles",
        data={
            "name": "Xem tài khoản",
            "description": "Chỉ xem",
            "permissions": ["users.view", "khong.ton_tai"],
        },
        headers=HX,
    )
    assert created.status_code == 200
    viewer = role(app, "xem_tai_khoan")
    assert viewer is not None and [p.key for p in viewer.permissions] == ["users.view"]

    member = make_user("linh@example.com", name="Lê Thị Linh")
    client.post(
        f"/users/{member.id}",
        data={
            "name": "Lê Thị Linh",
            "email": "linh@example.com",
            "roles": ["member", "xem_tai_khoan"],
        },
        headers=HX,
    )
    page = client_as(member).get("/users")

    assert page.status_code == 200
    assert "Thêm tài khoản" not in page.text
    assert 'hx-get="/users/' not in page.text  # no edit buttons


def test_role_name_must_be_present_and_unique(client: TestClient) -> None:
    empty = client.post("/roles", data={"name": " "}, headers=HX)
    duplicate = client.post("/roles", data={"name": "thành viên"}, headers=HX)

    assert empty.status_code == 422 and "Tên nhóm không được để trống." in empty.text
    assert duplicate.status_code == 422 and "Đã có nhóm tên này." in duplicate.text


def test_editing_member_permissions_takes_effect(
    app: FastAPI, client: TestClient, make_user: MakeUser, client_as: Callable[[User], TestClient]
) -> None:
    member_client = client_as(make_user())
    member_role = role(app, "member")
    assert member_client.get("/users").status_code == 403

    response = client.post(
        f"/roles/{member_role.id}",  # type: ignore[union-attr]
        data={"name": "Thành viên", "description": "", "permissions": ["users.view"]},
        headers=HX,
    )

    assert json.loads(response.headers["HX-Trigger"])["sc:panel-close"] is True
    assert member_client.get("/users").status_code == 200


def test_the_admin_role_is_read_only(app: FastAPI, client: TestClient) -> None:
    admin = role(app, "admin")

    panel = client.get(f"/roles/{admin.id}/edit", headers=HX).text  # type: ignore[union-attr]
    attempt = client.post(
        f"/roles/{admin.id}",
        data={"name": "Khác", "permissions": []},
        headers=HX,  # type: ignore[union-attr]
    )

    assert "luôn có toàn quyền" in panel
    assert 'type="submit"' not in panel
    assert attempt.status_code == 409
    assert role(app, "admin").name == "Quản trị viên"  # type: ignore[union-attr]


def test_delete_rules(app: FastAPI, client: TestClient, make_user: MakeUser) -> None:
    client.post("/roles", data={"name": "Tạm thời"}, headers=HX)
    client.post("/roles", data={"name": "Đang dùng"}, headers=HX)
    make_user(roles=("dang_dung",))

    for key, status in [("admin", 409), ("member", 409), ("dang_dung", 409), ("tam_thoi", 200)]:
        target = role(app, key)
        response = client.post(f"/roles/{target.id}/delete", headers={"HX-Request": "true"})  # type: ignore[union-attr]
        assert response.status_code == status, key

    assert role(app, "tam_thoi") is None
    assert role(app, "dang_dung") is not None


def test_role_in_use_explains_how_many_users_hold_it(
    app: FastAPI, client: TestClient, make_user: MakeUser
) -> None:
    client.post("/roles", data={"name": "Đang dùng"}, headers=HX)
    make_user(roles=("dang_dung",))
    make_user(roles=("dang_dung",))

    response = client.post(
        f"/roles/{role(app, 'dang_dung').id}/delete", headers={"HX-Request": "true"}
    )  # type: ignore[union-attr]

    assert "2 người dùng" in toast(response)["message"]


def test_people_without_roles_manage_cannot_open_roles(
    make_user: MakeUser, client_as: Callable[[User], TestClient]
) -> None:
    member = client_as(make_user())

    assert 'href="/roles"' not in member.get("/").text
    assert member.get("/roles").status_code == 403
