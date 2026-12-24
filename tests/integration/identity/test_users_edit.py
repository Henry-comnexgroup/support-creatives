import json
import re
from collections.abc import Callable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.modules.identity.models import Permission, Role, User
from tests.conftest import MakeUser

HX = {"HX-Request": "true", "HX-Target": "panel-body"}


def viewer_role(app: FastAPI) -> None:
    with app.state.sessionmaker() as db:
        db.add(
            Role(key="viewer", name="Xem tài khoản", permissions=[db.get(Permission, "users.view")])
        )
        db.commit()


def load(app: FastAPI, email: str) -> User | None:
    with app.state.sessionmaker() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user is not None:
            _ = [r.key for r in user.roles]
        return user


def create(client: TestClient, **form: object):  # type: ignore[no-untyped-def]
    data = {"name": "Trần Minh", "email": "minh@example.com", "roles": ["member"]} | form
    return client.post("/users", data=data, headers=HX)


def test_new_user_panel(client: TestClient) -> None:
    html = client.get("/users/new", headers=HX).text

    assert "<html" not in html
    assert 'id="panel-title"' in html
    assert re.search(r'value="member" checked', html)
    assert 'value="admin"' in html


def test_create_shows_the_temporary_password_once(app: FastAPI, client: TestClient) -> None:
    response = create(client, email="Minh@Example.com", roles=["member", "admin"])

    assert response.status_code == 200
    temp = re.search(r'<code id="temp-password"[^>]*>([^<]+)</code>', response.text).group(1)  # type: ignore[union-attr]
    assert len(temp) == 16
    assert response.headers["cache-control"] == "no-store"
    assert "users:changed" in json.loads(response.headers["HX-Trigger"])
    user = load(app, "minh@example.com")
    assert user is not None and user.must_change_password
    assert sorted(r.key for r in user.roles) == ["admin", "member"]
    assert app.state.passwords.verify(temp, user.password_hash)
    assert temp not in client.get("/users").text
    assert temp not in client.get(f"/users/{user.id}/edit", headers=HX).text


@pytest.mark.parametrize(
    ("form", "message"),
    [
        ({"email": "ADMIN@example.com"}, "Email này đã có tài khoản."),
        ({"email": "khong-phai-email"}, "Email không hợp lệ."),
        ({"roles": []}, "Chọn ít nhất một nhóm quyền."),
        ({"name": "  "}, "Tên không được để trống."),
    ],
)
def test_create_validation_errors_stay_in_the_panel(
    app: FastAPI, client: TestClient, form: dict[str, object], message: str
) -> None:
    response = create(client, **form)

    assert response.status_code == 422
    assert message in response.text
    assert 'id="panel-title"' in response.text
    assert load(app, "minh@example.com") is None


def test_edit_updates_and_closes_the_panel(
    app: FastAPI, client: TestClient, make_user: MakeUser
) -> None:
    user = make_user("cu@example.com", name="Tên Cũ")

    panel = client.get(f"/users/{user.id}/edit", headers=HX).text
    response = client.post(
        f"/users/{user.id}",
        data={"name": "Tên Mới", "email": "moi@example.com", "roles": ["member"]},
        headers=HX,
    )

    assert 'value="Tên Cũ"' in panel
    events = json.loads(response.headers["HX-Trigger"])
    assert events["sc:panel-close"] is True and "users:changed" in events
    saved = load(app, "moi@example.com")
    assert saved is not None and saved.name == "Tên Mới"


def test_edit_of_a_missing_user_is_404(client: TestClient) -> None:
    assert client.get("/users/99999/edit", headers=HX).status_code == 404


def test_view_only_users_cannot_create_or_edit(
    app: FastAPI, make_user: MakeUser, client_as: Callable[[User], TestClient]
) -> None:
    viewer_role(app)
    viewer = client_as(make_user(roles=("viewer",)))
    target = make_user("muc-tieu@example.com")

    page = viewer.get("/users")
    assert page.status_code == 200
    assert "Thêm tài khoản" not in page.text
    assert viewer.get("/users/new", headers=HX).status_code == 403
    assert create(viewer).status_code == 403
    assert viewer.post(f"/users/{target.id}", data={"name": "x"}, headers=HX).status_code == 403
