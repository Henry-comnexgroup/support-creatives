from collections.abc import Callable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.modules.identity.models import User
from tests.conftest import MakeUser

OLD = "mat-khau-cu-dai-du"
NEW = "mat-khau-moi-dai-du"


@pytest.fixture
def forced(make_user: MakeUser) -> User:
    return make_user("doi@example.com", name="Đỗ Ngọc Ân", password=OLD, must_change_password=True)


def change(client: TestClient, current: str, new: str, confirm: str | None = None):  # type: ignore[no-untyped-def]
    return client.post(
        "/account/password",
        data={"current_password": current, "new_password": new, "confirm_password": confirm or new},
        follow_redirects=False,
    )


def test_forced_change_blocks_every_page_but_the_password_page_and_logout(
    forced: User, client_as: Callable[[User], TestClient]
) -> None:
    c = client_as(forced)

    home = c.get("/", follow_redirects=False)
    assert home.status_code == 303
    assert home.headers["location"] == "/account/password"
    assert c.get("/_ui/panel-demo", headers={"HX-Request": "true"}).headers["hx-redirect"] == (
        "/account/password"
    )
    assert c.get("/", headers={"Accept": "application/json"}).status_code == 403
    page = c.get("/account/password")
    assert page.status_code == 200
    assert "Bạn cần đặt mật khẩu mới" in page.text
    assert c.post("/logout", follow_redirects=False).headers["location"] == "/login"


@pytest.mark.parametrize(
    ("current", "new", "confirm", "message"),
    [
        ("sai-mat-khau-hien-tai", NEW, None, "Mật khẩu hiện tại không đúng."),
        (OLD, OLD, None, "khác mật khẩu hiện tại"),
        (OLD, "ngan", None, "ít nhất 10 ký tự"),
        (OLD, NEW, "khong-khop-gi-ca", "Mật khẩu nhập lại không khớp."),
    ],
)
def test_password_change_errors_are_shown(
    forced: User,
    client_as: Callable[[User], TestClient],
    current: str,
    new: str,
    confirm: str | None,
    message: str,
) -> None:
    response = change(client_as(forced), current, new, confirm)

    assert response.status_code == 400
    assert message in response.text


def test_successful_change_lifts_the_block_and_ends_other_sessions(
    app: FastAPI, forced: User, client_as: Callable[[User], TestClient]
) -> None:
    current, other = client_as(forced), client_as(forced)

    response = change(current, OLD, NEW)

    assert response.status_code == 303
    assert response.headers["location"] == "/"
    assert current.get("/profiles", follow_redirects=False).status_code == 200
    assert other.get("/", follow_redirects=False).headers["location"].startswith("/login")
    with app.state.sessionmaker() as db:
        saved = db.get(User, forced.id)
        assert saved.must_change_password is False  # type: ignore[union-attr]
        assert app.state.passwords.verify(NEW, saved.password_hash)  # type: ignore[union-attr]


def test_account_page_lists_details_and_sessions(
    make_user: MakeUser, client_as: Callable[[User], TestClient]
) -> None:
    user = make_user("linh@example.com", name="Lê Thị Linh", password=OLD)
    current, _other = client_as(user), client_as(user)

    html = current.get("/account").text

    assert "linh@example.com" in html
    assert "Thành viên" in html
    assert html.count("data-session-row") == 2
    assert "Phiên này" in html


def test_log_out_other_sessions(
    make_user: MakeUser, client_as: Callable[[User], TestClient]
) -> None:
    user = make_user(password=OLD)
    current, other = client_as(user), client_as(user)

    response = current.post("/account/sessions/revoke-others", follow_redirects=False)

    assert response.status_code == 303
    assert current.get("/profiles", follow_redirects=False).status_code == 200
    assert other.get("/", follow_redirects=False).status_code == 303


def test_edit_own_name(
    app: FastAPI, make_user: MakeUser, client_as: Callable[[User], TestClient]
) -> None:
    user = make_user(password=OLD)
    c = client_as(user)

    assert "Tên không được để trống." in c.post("/account", data={"name": "   "}).text
    assert (
        c.post("/account", data={"name": "  Phạm Minh Huy "}, follow_redirects=False).status_code
        == 303
    )
    with app.state.sessionmaker() as db:
        assert db.get(User, user.id).name == "Phạm Minh Huy"  # type: ignore[union-attr]
