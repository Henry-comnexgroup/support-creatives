from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.modules.identity.deps import CurrentUser
from app.modules.identity.sessions import COOKIE
from tests.integration.identity.conftest import FakeClock


def test_pages_redirect_to_login_with_next(anon_client: TestClient) -> None:
    for path, expected in [
        ("/", "/login?next=/"),
        ("/_ui?tab=bang", "/login?next=/_ui%3Ftab%3Dbang"),
        ("/khong-co", "/login?next=/khong-co"),
    ]:
        response = anon_client.get(path, follow_redirects=False)
        assert response.status_code == 303, path
        assert response.headers["location"] == expected, path


def test_htmx_requests_get_401_with_hx_redirect(anon_client: TestClient) -> None:
    response = anon_client.get("/_ui/panel-demo", headers={"HX-Request": "true"})

    assert response.status_code == 401
    assert response.headers["hx-redirect"] == "/login"


def test_json_clients_get_401(anon_client: TestClient) -> None:
    response = anon_client.get("/", headers={"Accept": "application/json"})

    assert response.status_code == 401
    assert response.json() == {"detail": "Chưa đăng nhập"}


def test_public_paths_stay_open(anon_client: TestClient) -> None:
    assert anon_client.get("/healthz").status_code == 200
    assert anon_client.get("/static/js/htmx.min.js").status_code == 200
    login = anon_client.get("/login", follow_redirects=False)
    assert login.status_code != 303


def test_unknown_session_token_counts_as_anonymous(anon_client: TestClient) -> None:
    anon_client.cookies.set(COOKIE, "token-khong-ton-tai")

    assert anon_client.get("/", follow_redirects=False).status_code == 303


def test_logged_in_user_reaches_pages_and_current_user(app: FastAPI, client: TestClient) -> None:
    @app.get("/_whoami")
    def whoami(user: CurrentUser) -> dict[str, str]:
        return {"email": user.email}

    assert client.get("/profiles").status_code == 200
    assert client.get("/_whoami").json() == {"email": "admin@example.com"}


def test_expired_session_is_sent_back_to_login(fake_clock: FakeClock, client: TestClient) -> None:
    assert client.get("/profiles", follow_redirects=False).status_code == 200

    fake_clock.advance(days=7, seconds=1)

    assert client.get("/", follow_redirects=False).status_code == 303
