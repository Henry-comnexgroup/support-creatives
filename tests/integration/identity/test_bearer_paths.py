"""Paths served with a Bearer token instead of the session cookie; extra public paths."""

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.modules.identity.middleware import register_bearer_path, register_public_prefix
from app.modules.identity.models import Role, User
from app.modules.identity.service_roles import effective_permissions
from tests.conftest import MakeUser, login_as

PATH = "/x-bearer"


def _who(request: Request) -> dict[str, object]:
    user = request.state.user
    return {
        "email": user.email,
        "session": request.state.session is None,
        "can_chat": "chat.use" in request.state.permissions,
    }


@pytest.fixture
def tokens(app: FastAPI) -> dict[str, User]:
    """token -> user; the verifier loads the user the way a real one would."""
    issued: dict[str, User] = {}

    def verifier(app: FastAPI, token: str) -> tuple[User, frozenset[str]] | None:
        user = issued.get(token)
        if user is None:
            return None
        with app.state.sessionmaker() as db:
            loaded = db.get(User, user.id)
            assert loaded is not None
            return loaded, effective_permissions(loaded)

    register_bearer_path(app, PATH, verifier, permission="chat.use")
    app.add_api_route(PATH, _who, methods=["GET", "POST"])
    return issued


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_a_valid_token_reaches_the_route_as_its_user(
    app: FastAPI, tokens: dict[str, User], make_user: MakeUser
) -> None:
    tokens["good"] = make_user("member@example.com")  # member holds chat.use (D27)
    with TestClient(app) as client:
        response = client.post(PATH, headers=_bearer("good"))
    assert response.status_code == 200
    assert response.json() == {"email": "member@example.com", "session": True, "can_chat": True}


@pytest.mark.parametrize(
    "headers",
    [{}, {"Authorization": "Bearer wrong"}, {"Authorization": "Basic good"}, _bearer("")],
)
def test_a_missing_or_wrong_token_is_401_json(
    app: FastAPI, tokens: dict[str, User], make_user: MakeUser, headers: dict[str, str]
) -> None:
    tokens["good"] = make_user()
    with TestClient(app) as client:
        response = client.post(PATH, headers=headers)
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.json() == {"detail": "Token không hợp lệ hoặc đã hết hạn."}


def test_the_session_cookie_alone_does_not_open_a_bearer_path(
    app: FastAPI, tokens: dict[str, User], make_user: MakeUser
) -> None:
    user = make_user(roles=("admin",))
    with TestClient(app) as client:
        login_as(app, client, user)
        response = client.post(PATH)
    assert response.status_code == 401


def test_no_csrf_is_asked_on_a_bearer_path(
    app: FastAPI, tokens: dict[str, User], make_user: MakeUser
) -> None:
    user = make_user()
    tokens["good"] = user
    with TestClient(app) as client:
        login_as(app, client, user)
        del client.headers["X-CSRF-Token"]
        response = client.post(PATH, headers=_bearer("good"))
    assert response.status_code == 200


def test_a_user_without_the_path_permission_is_403(
    app: FastAPI, tokens: dict[str, User], make_user: MakeUser
) -> None:
    with app.state.sessionmaker() as db:
        db.add(Role(key="nothing", name="nothing", permissions=[]))
        db.commit()
    tokens["good"] = make_user(roles=("nothing",))
    with TestClient(app) as client:
        response = client.post(PATH, headers=_bearer("good"))
    assert response.status_code == 403
    assert response.json() == {"detail": "Bạn không có quyền dùng tính năng này."}


def test_a_user_who_must_change_password_is_403(
    app: FastAPI, tokens: dict[str, User], make_user: MakeUser
) -> None:
    tokens["good"] = make_user(must_change_password=True)
    with TestClient(app) as client:
        response = client.post(PATH, headers=_bearer("good"))
    assert response.status_code == 403
    assert response.json() == {"detail": "Bạn phải đổi mật khẩu trước khi tiếp tục."}


def test_a_token_does_not_open_other_pages(
    app: FastAPI, tokens: dict[str, User], make_user: MakeUser
) -> None:
    tokens["good"] = make_user(roles=("admin",))
    with TestClient(app) as client:
        response = client.get("/account", headers={**_bearer("good"), "Accept": "application/json"})
    assert response.status_code == 401


def test_a_registered_public_prefix_needs_no_login(app: FastAPI) -> None:
    register_public_prefix(app, "/x-open/")
    app.add_api_route("/x-open/{ticket}", lambda ticket: {"ticket": ticket}, methods=["POST"])
    with TestClient(app) as client:
        response = client.post("/x-open/abc")
        closed = client.post("/x-closed", headers={"Accept": "application/json"})
    assert response.status_code == 200
    assert response.json() == {"ticket": "abc"}
    assert closed.status_code == 401
