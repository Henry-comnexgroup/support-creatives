"""The "Kết nối Claude (MCP)" block on /account, and tokens dropped on reset or lock."""

import re
from collections.abc import Callable

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.modules.identity import service_users
from app.modules.identity.models import User
from app.modules.mcp import tokens
from app.modules.mcp.models import McpToken
from tests.conftest import MakeUser
from tests.integration.mcp.conftest import issue_token

COMMAND = re.compile(
    r"claude mcp add --transport http support-creatives http://testserver/mcp "
    r"--header &#34;Authorization: Bearer (scm_[\w-]+)&#34;"
)


def _rows(app: FastAPI, user: User) -> list[McpToken]:
    with app.state.sessionmaker() as db:
        return list(db.scalars(select(McpToken).where(McpToken.user_id == user.id)))


def test_people_without_mcp_use_do_not_see_the_block(
    client_with: Callable[..., TestClient],
) -> None:
    html = client_with("chat.use").get("/account").text
    assert "Kết nối Claude (MCP)" not in html


def test_the_block_lists_my_tokens_but_never_shows_them(app: FastAPI, client: TestClient) -> None:
    admin = _admin(app)
    token = issue_token(app, admin, "Laptop Vũ")
    html = client.get("/account").text
    assert "Kết nối Claude (MCP)" in html
    assert "Laptop Vũ" in html
    assert f"{token[:8]}…" in html
    assert token not in html
    assert "chưa dùng" in html


def test_creating_a_token_shows_it_once_with_the_command(app: FastAPI, client: TestClient) -> None:
    response = client.post("/account/mcp-tokens", data={"label": "Laptop"})
    assert response.status_code == 200
    match = COMMAND.search(response.text)
    assert match is not None, response.text
    token = match.group(1)
    with app.state.sessionmaker() as db:
        assert tokens.verify(db, token) is not None
    assert token not in client.get("/account").text


def test_a_bad_label_is_shown_under_the_field(app: FastAPI, client: TestClient) -> None:
    issue_token(app, _admin(app), "Laptop")
    response = client.post("/account/mcp-tokens", data={"label": "laptop"})
    assert response.status_code == 422
    assert "Bạn đã có token tên này." in response.text
    assert COMMAND.search(response.text) is None


def test_creating_needs_csrf(app: FastAPI, client: TestClient) -> None:
    del client.headers["X-CSRF-Token"]
    response = client.post("/account/mcp-tokens", data={"label": "Laptop"})
    assert response.status_code == 403
    assert _rows(app, _admin(app)) == []


def test_creating_needs_mcp_use(client_with: Callable[..., TestClient]) -> None:
    response = client_with("chat.use").post("/account/mcp-tokens", data={"label": "Laptop"})
    assert response.status_code == 403


def test_revoking_my_token(app: FastAPI, client: TestClient) -> None:
    admin = _admin(app)
    token = issue_token(app, admin, "Laptop")
    row_id = _rows(app, admin)[0].id
    response = client.post(f"/account/mcp-tokens/{row_id}/delete", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/account"
    with app.state.sessionmaker() as db:
        assert tokens.verify(db, token) is None


def test_revoking_someone_elses_token_is_404(
    app: FastAPI, client: TestClient, make_user: MakeUser
) -> None:
    other = make_user()
    token = issue_token(app, other, "Của người khác")
    response = client.post(f"/account/mcp-tokens/{_rows(app, other)[0].id}/delete")
    assert response.status_code == 404
    with app.state.sessionmaker() as db:
        assert tokens.verify(db, token) is not None


def test_an_admin_reset_or_lock_drops_the_users_tokens(
    app: FastAPI, client: TestClient, make_user: MakeUser
) -> None:
    reset_me, lock_me, keep = make_user(), make_user(), make_user()
    for user in (reset_me, lock_me, keep):
        issue_token(app, user)

    assert client.post(f"/users/{reset_me.id}/reset-password").status_code == 200
    assert client.post(f"/users/{lock_me.id}/lock").status_code == 200

    assert _rows(app, reset_me) == []
    assert _rows(app, lock_me) == []
    assert len(_rows(app, keep)) == 1


def test_the_reset_password_command_drops_tokens_too(app: FastAPI, make_user: MakeUser) -> None:
    user = make_user()
    issue_token(app, user)
    with app.state.sessionmaker() as db:
        loaded = db.get(User, user.id)
        assert loaded is not None
        service_users.reset_password(db, app.state.passwords, loaded)
    assert _rows(app, user) == []


def test_changing_my_own_password_keeps_my_tokens(app: FastAPI, make_user: MakeUser) -> None:
    user = make_user(password="Mat-khau-cu-123")
    issue_token(app, user)
    with TestClient(app) as browser:
        from tests.conftest import login_as

        login_as(app, browser, user)
        response = browser.post(
            "/account/password",
            data={
                "current_password": "Mat-khau-cu-123",
                "new_password": "Mat-khau-moi-456",
                "confirm_password": "Mat-khau-moi-456",
            },
        )
    assert response.status_code in (200, 303)
    assert len(_rows(app, user)) == 1


def _admin(app: FastAPI) -> User:
    with app.state.sessionmaker() as db:
        admin = db.scalar(select(User).where(User.email == "admin@example.com"))
        assert admin is not None
        return admin
