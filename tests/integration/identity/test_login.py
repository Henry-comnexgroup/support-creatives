import re
from datetime import timedelta

from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import func, select

from app.modules.identity.models import LoginAttempt, User
from app.modules.identity.service_auth import GENERIC_ERROR, LOCKED_ERROR
from app.modules.identity.sessions import COOKIE
from tests.conftest import MakeUser
from tests.integration.identity.conftest import FakeClock

PASSWORD = "mat-khau-dung-roi"


def login(client: TestClient, email: str, password: str, next_url: str = "/") -> Response:
    page = client.get("/login")
    token = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)  # type: ignore[union-attr]
    return client.post(
        "/login",
        data={"email": email, "password": password, "csrf_token": token, "next": next_url},
        follow_redirects=False,
    )


def test_login_page_sets_a_matching_login_csrf_token(anon_client: TestClient) -> None:
    page = anon_client.get("/login")

    assert page.status_code == 200
    assert 'type="password"' in page.text
    assert 'class="sb-logo"' not in page.text  # no sidebar before login
    token = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)  # type: ignore[union-attr]
    assert anon_client.cookies["sc_login_csrf"] == token


def test_correct_password_starts_a_session_and_follows_next(
    anon_client: TestClient, make_user: MakeUser, db
) -> None:
    user = make_user("an@example.com", password=PASSWORD)

    response = login(anon_client, "AN@example.com", PASSWORD, next_url="/_ui")

    assert response.status_code == 303
    assert response.headers["location"] == "/_ui"
    assert COOKIE in response.cookies
    assert anon_client.get("/profiles", follow_redirects=False).status_code == 200
    assert db.get(User, user.id).last_login_at is not None


def test_unsafe_next_falls_back_to_home(anon_client: TestClient, make_user: MakeUser) -> None:
    make_user("an@example.com", password=PASSWORD)

    response = login(anon_client, "an@example.com", PASSWORD, next_url="//evil.com")

    assert response.headers["location"] == "/"


def test_wrong_password_unknown_email_and_locked_user_get_the_same_message(
    anon_client: TestClient, make_user: MakeUser
) -> None:
    make_user("an@example.com", password=PASSWORD)
    make_user("khoa@example.com", password=PASSWORD, is_active=False)

    for email, password in [
        ("an@example.com", "sai-mat-khau-1"),
        ("khong-co@example.com", PASSWORD),
        ("khoa@example.com", PASSWORD),
    ]:
        response = login(anon_client, email, password)
        assert response.status_code == 400, email
        assert GENERIC_ERROR in response.text, email
        assert COOKIE not in response.cookies, email


def test_missing_or_wrong_login_csrf_is_refused(
    anon_client: TestClient, make_user: MakeUser
) -> None:
    make_user("an@example.com", password=PASSWORD)
    anon_client.get("/login")

    response = anon_client.post(
        "/login",
        data={"email": "an@example.com", "password": PASSWORD, "csrf_token": "sai"},
        follow_redirects=False,
    )

    assert response.status_code == 400
    assert "Phiên làm việc của trang đăng nhập đã hết hạn" in response.text
    assert COOKIE not in response.cookies


def test_five_failures_lock_the_email_for_fifteen_minutes(
    fake_clock: FakeClock, anon_client: TestClient, make_user: MakeUser
) -> None:
    make_user("an@example.com", password=PASSWORD)
    for attempt in range(5):
        assert login(anon_client, "an@example.com", f"sai-mat-khau-{attempt}").status_code == 400

    locked = login(anon_client, "an@example.com", PASSWORD)
    assert locked.status_code == 429
    assert LOCKED_ERROR in locked.text

    fake_clock.advance(minutes=15, seconds=1)
    assert login(anon_client, "an@example.com", PASSWORD).status_code == 303


def test_twenty_failures_from_one_ip_lock_that_ip(
    fake_clock: FakeClock, anon_client: TestClient, make_user: MakeUser
) -> None:
    make_user("dung@example.com", password=PASSWORD)
    for attempt in range(20):
        login(anon_client, f"nguoi{attempt}@example.com", "sai-mat-khau-roi")

    assert LOCKED_ERROR in login(anon_client, "dung@example.com", PASSWORD).text


def test_old_attempts_are_pruned(
    fake_clock: FakeClock, app: FastAPI, anon_client: TestClient, db
) -> None:
    login(anon_client, "a@example.com", "sai-mat-khau-roi")
    fake_clock.advance(days=31)

    login(anon_client, "b@example.com", "sai-mat-khau-roi")

    db.expire_all()
    assert db.scalar(select(func.count()).select_from(LoginAttempt)) == 1
    assert fake_clock.current - timedelta(days=31) < fake_clock.current


def test_logged_in_user_visiting_login_goes_home(client: TestClient) -> None:
    response = client.get("/login", follow_redirects=False)

    assert response.status_code == 303
    assert response.headers["location"] == "/"


def test_logout_kills_the_session_server_side(client: TestClient) -> None:
    old_cookie = client.cookies[COOKIE]

    response = client.post("/logout", follow_redirects=False)

    assert response.status_code == 303
    assert response.headers["location"] == "/login"
    client.cookies.set(COOKIE, old_cookie)  # replaying the old cookie must not work
    assert client.get("/", follow_redirects=False).status_code == 303


def test_a_second_login_page_request_keeps_the_open_form_valid(
    anon_client: TestClient, make_user: MakeUser
) -> None:
    make_user("an@example.com", password=PASSWORD)
    first = anon_client.get("/login")
    token = re.search(r'name="csrf_token" value="([^"]+)"', first.text).group(1)  # type: ignore[union-attr]

    anon_client.get("/login?next=/favicon.ico")  # a second tab, or the browser's favicon retry
    response = anon_client.post(
        "/login",
        data={"email": "an@example.com", "password": PASSWORD, "csrf_token": token, "next": "/"},
        follow_redirects=False,
    )

    assert response.status_code == 303


def test_favicon_is_not_redirected_to_the_login_page(anon_client: TestClient) -> None:
    assert anon_client.get("/favicon.ico", follow_redirects=False).status_code == 404
