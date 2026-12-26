"""The whole first-login path through real forms: log in, forced change, then the app."""

import re

from fastapi.testclient import TestClient

from tests.conftest import MakeUser


def test_first_login_forces_a_new_password_then_opens_the_app(
    anon_client: TestClient, make_user: MakeUser
) -> None:
    make_user("moi@example.com", password="mat-khau-tam-thoi", must_change_password=True)
    page = anon_client.get("/login?next=/_ui")
    token = re.search(r'name="csrf_token" value="([^"]+)"', page.text).group(1)  # type: ignore[union-attr]

    logged_in = anon_client.post(
        "/login",
        data={
            "email": "moi@example.com",
            "password": "mat-khau-tam-thoi",
            "csrf_token": token,
            "next": "/_ui",
        },
    )
    assert logged_in.url.path == "/account/password"
    assert "Bạn cần đặt mật khẩu mới" in logged_in.text

    form_token = re.search(r'name="csrf_token" value="([^"]+)"', logged_in.text).group(1)  # type: ignore[union-attr]
    changed = anon_client.post(
        "/account/password",
        data={
            "csrf_token": form_token,
            "current_password": "mat-khau-tam-thoi",
            "new_password": "mat-khau-cua-rieng-toi",
            "confirm_password": "mat-khau-cua-rieng-toi",
        },
    )
    assert changed.url.path == "/profiles"  # the home page sends people with profiles.view here
    assert "Đã đổi mật khẩu." in changed.text
    assert anon_client.get("/_ui").status_code == 200
