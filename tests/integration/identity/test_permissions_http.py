import json
from collections.abc import Callable
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.testclient import TestClient
from jinja2 import DictLoader

from app.modules.identity.deps import require
from app.modules.identity.models import User
from app.nav import NavItem
from app.web.render import render
from tests.conftest import MakeUser


@pytest.fixture
def member_client(make_user: MakeUser, client_as: Callable[[User], TestClient]) -> TestClient:
    return client_as(make_user(name="Lê Thị Linh", roles=("member",)))


@pytest.fixture
def guarded_app(app: FastAPI) -> FastAPI:
    app.state.templates.env.loader.loaders.append(
        DictLoader(
            {"_can.html": "{% if can('users.view') %}CO-QUYEN{% else %}KHONG-QUYEN{% endif %}"}
        )
    )

    @app.get("/_guarded", response_class=HTMLResponse)
    def guarded(
        request: Request, user: Annotated[User, Depends(require("users.view"))]
    ) -> HTMLResponse:
        return HTMLResponse(f"xin chào {user.email}")

    @app.get("/_can", response_class=HTMLResponse)
    def can_page(request: Request) -> HTMLResponse:
        return render(request, "_can.html")

    return app


def test_admin_passes_any_require(guarded_app: FastAPI, client: TestClient) -> None:
    assert client.get("/_guarded").status_code == 200


def test_member_without_the_permission_gets_the_403_page(
    guarded_app: FastAPI, member_client: TestClient
) -> None:
    response = member_client.get("/_guarded")

    assert response.status_code == 403
    assert "Bạn không có quyền vào trang này." in response.text
    assert 'class="sb-logo"' in response.text


def test_htmx_403_comes_with_an_error_toast(
    guarded_app: FastAPI, member_client: TestClient
) -> None:
    response = member_client.get("/_guarded", headers={"HX-Request": "true"})

    assert response.status_code == 403
    assert json.loads(response.headers["HX-Trigger"])["sc:toast"]["tone"] == "error"


def test_json_403(guarded_app: FastAPI, member_client: TestClient) -> None:
    response = member_client.get("/_guarded", headers={"Accept": "application/json"})

    assert response.status_code == 403
    assert response.json() == {"detail": "Bạn không có quyền vào trang này."}


def test_can_in_templates(
    guarded_app: FastAPI, client: TestClient, member_client: TestClient
) -> None:
    assert client.get("/_can").text == "CO-QUYEN"
    assert member_client.get("/_can").text == "KHONG-QUYEN"


def test_menu_hides_items_the_user_may_not_open(
    app: FastAPI, client: TestClient, member_client: TestClient
) -> None:
    app.state.nav.register(NavItem("Mục riêng tư", "/_rieng", "users", permission="users.view"))
    app.state.nav.register(NavItem("Mục chung", "/_chung", "house"))

    admin_html, member_html = client.get("/").text, member_client.get("/").text

    assert "Mục riêng tư" in admin_html and "Mục chung" in admin_html
    assert "Mục riêng tư" not in member_html and "Mục chung" in member_html


def test_sidebar_footer_shows_the_logged_in_user(member_client: TestClient) -> None:
    html = member_client.get("/").text

    assert '<span class="av">LL</span>' in html
    assert "Lê Thị Linh" in html
    assert "Thành viên" in html
    assert 'href="/account"' in html
