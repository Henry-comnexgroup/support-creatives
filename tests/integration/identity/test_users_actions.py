import json
import re
from collections.abc import Callable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.modules.identity.models import Permission, Role, User
from app.modules.identity.service_auth import GENERIC_ERROR
from app.modules.identity.service_users import LAST_ADMIN
from tests.conftest import MakeUser

HX = {"HX-Request": "true"}
PASSWORD = "mat-khau-cua-nguoi-dung"


def fresh(app: FastAPI, user: User) -> User:
    with app.state.sessionmaker() as db:
        loaded = db.get(User, user.id)
        assert loaded is not None
        _ = [r.key for r in loaded.roles]
        return loaded


def toast(response) -> dict[str, str]:  # type: ignore[no-untyped-def]
    return json.loads(response.headers["HX-Trigger"])["sc:toast"]


@pytest.fixture
def manager(
    app: FastAPI,
    client: TestClient,  # creates admin@example.com, the only admin
    make_user: MakeUser,
    client_as: Callable[[User], TestClient],
) -> TestClient:
    """Someone who may manage users but is not an admin."""
    with app.state.sessionmaker() as db:
        perms = [db.get(Permission, "users.view"), db.get(Permission, "users.manage")]
        db.add(Role(key="user_manager", name="Quản lý tài khoản", permissions=perms))
        db.commit()
    return client_as(make_user("quan-ly@example.com", roles=("user_manager",)))


def test_reset_password_shows_a_new_temporary_password_and_ends_sessions(
    app: FastAPI, client: TestClient, make_user: MakeUser, client_as: Callable[[User], TestClient]
) -> None:
    target = make_user("an@example.com", password=PASSWORD)
    their_browser = client_as(target)

    response = client.post(f"/users/{target.id}/reset-password", headers=HX)

    temp = re.search(r'<code id="temp-password"[^>]*>([^<]+)</code>', response.text).group(1)  # type: ignore[union-attr]
    saved = fresh(app, target)
    assert saved.must_change_password is True
    assert app.state.passwords.verify(temp, saved.password_hash)
    assert response.headers["cache-control"] == "no-store"
    assert their_browser.get("/", follow_redirects=False).status_code == 303


def test_lock_ends_sessions_and_blocks_login_unlock_restores(
    app: FastAPI,
    client: TestClient,
    anon_client: TestClient,
    make_user: MakeUser,
    client_as: Callable[[User], TestClient],
) -> None:
    target = make_user("an@example.com", password=PASSWORD)
    their_browser = client_as(target)

    locked = client.post(f"/users/{target.id}/lock", headers=HX)

    assert locked.status_code == 200
    assert toast(locked)["tone"] == "success"
    assert fresh(app, target).is_active is False
    assert their_browser.get("/", follow_redirects=False).status_code == 303
    page = anon_client.get("/login")
    token = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)  # type: ignore[union-attr]
    login = anon_client.post(
        "/login", data={"email": "an@example.com", "password": PASSWORD, "csrf_token": token}
    )
    assert GENERIC_ERROR in login.text

    client.post(f"/users/{target.id}/unlock", headers=HX)
    assert fresh(app, target).is_active is True


def test_nobody_can_lock_themselves(app: FastAPI, client: TestClient) -> None:
    with app.state.sessionmaker() as db:
        admin = db.scalar(select(User).where(User.email == "admin@example.com"))

    response = client.post(f"/users/{admin.id}/lock", headers=HX)  # type: ignore[union-attr]

    assert response.status_code == 409
    assert toast(response)["tone"] == "error"
    assert "tự khóa" in toast(response)["message"]


def test_the_last_active_admin_cannot_be_locked(app: FastAPI, manager: TestClient) -> None:
    with app.state.sessionmaker() as db:
        admin = db.scalar(select(User).where(User.email == "admin@example.com"))

    response = manager.post(f"/users/{admin.id}/lock", headers=HX)  # type: ignore[union-attr]

    assert response.status_code == 409
    assert toast(response)["message"] == LAST_ADMIN
    assert fresh(app, admin).is_active is True  # type: ignore[arg-type]


def test_admin_role_cannot_be_taken_from_the_last_active_admin(
    app: FastAPI, client: TestClient, manager: TestClient
) -> None:
    with app.state.sessionmaker() as db:
        admin = db.scalar(select(User).where(User.email == "admin@example.com"))

    response = manager.post(
        f"/users/{admin.id}",  # type: ignore[union-attr]
        data={"name": "Quản Trị Viên", "email": "admin@example.com", "roles": ["member"]},
        headers=HX,
    )

    assert response.status_code == 422
    assert LAST_ADMIN in response.text
    assert [r.key for r in fresh(app, admin).roles] == ["admin"]  # type: ignore[arg-type]


def test_with_a_second_admin_the_first_can_be_locked(
    app: FastAPI, manager: TestClient, make_user: MakeUser
) -> None:
    make_user("admin2@example.com", roles=("admin",))
    with app.state.sessionmaker() as db:
        admin = db.scalar(select(User).where(User.email == "admin@example.com"))

    assert manager.post(f"/users/{admin.id}/lock", headers=HX).status_code == 200  # type: ignore[union-attr]


def test_admins_reset_their_own_password_on_the_account_page(
    app: FastAPI, client: TestClient
) -> None:
    with app.state.sessionmaker() as db:
        admin = db.scalar(select(User).where(User.email == "admin@example.com"))

    response = client.post(f"/users/{admin.id}/reset-password", headers=HX)  # type: ignore[union-attr]

    assert response.status_code == 409
    assert "Tài khoản của tôi" in toast(response)["message"]


def test_edit_panel_offers_reset_and_lock_with_confirmation(
    client: TestClient, make_user: MakeUser
) -> None:
    target = make_user("an@example.com")

    html = client.get(f"/users/{target.id}/edit", headers=HX).text

    assert f'hx-post="/users/{target.id}/reset-password"' in html
    assert f'hx-post="/users/{target.id}/lock"' in html
    assert html.count("hx-confirm=") >= 2
