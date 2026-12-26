import re

from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.conftest import MakeUser
from tests.integration.gmail_accounts.conftest import RFC_SECRET, add_account

HX_TABLE = {"HX-Request": "true", "HX-Target": "gmail-table"}


def rows(html: str) -> list[str]:
    return re.findall(r'data-gmail-row="([^"]+)"', html)


def test_list_shows_accounts_and_never_a_secret(app: FastAPI, client: TestClient) -> None:
    add_account(
        app,
        "ban.hang@gmail.com",
        password="mat-khau-bi-mat",
        totp_secret=RFC_SECRET,
        backup_codes="ma-du-phong-1234",
        recovery_email="khoi.phuc@example.com",
        status="active",
        notes="mua ngày 24/12",
    )

    html = client.get("/gmail").text

    assert rows(html) == ["ban.hang@gmail.com"]
    for secret in ("mat-khau-bi-mat", RFC_SECRET, "ma-du-phong-1234"):
        assert secret not in html
    assert "Đang dùng" in html and "mua ngày 24/12" in html
    assert 'href="/gmail"' in html


def test_the_table_has_a_cookie_column_instead_of_recovery_email_and_2fa(
    app: FastAPI, client: TestClient
) -> None:
    add_account(app, "a@gmail.com", recovery_email="khoi.phuc@example.com", totp_secret=RFC_SECRET)

    html = client.get("/gmail").text

    headers = re.findall(r"<th[^>]*>([^<]*)</th>", html)
    assert "Email khôi phục" not in headers and "2FA" not in headers  # D38
    assert headers.index("Cookie") == headers.index("Trạng thái") + 1
    assert "khoi.phuc@example.com" not in html  # still searchable, no longer shown
    assert '<span class="chip">Có</span>' not in html and '<span class="dash">—</span>' in html


def test_filters_and_search(app: FastAPI, client: TestClient) -> None:
    add_account(app, "mot@gmail.com", status="active", totp_secret=RFC_SECRET)
    add_account(app, "hai@gmail.com", status="disabled", notes="Đã bị Google khóa")
    add_account(app, "ba@congty.vn", recovery_email="khoiphuc@example.com")

    assert rows(client.get("/gmail?status=disabled").text) == ["hai@gmail.com"]
    assert rows(client.get("/gmail?totp=yes").text) == ["mot@gmail.com"]
    assert rows(client.get("/gmail?totp=no").text) == ["ba@congty.vn", "hai@gmail.com"]
    assert rows(client.get("/gmail?q=da bi google khoa").text) == ["hai@gmail.com"]
    assert rows(client.get("/gmail?q=khoiphuc").text) == ["ba@congty.vn"]
    assert rows(client.get("/gmail?status=active&totp=no").text) == []
    assert "Chưa có tài khoản nào khớp bộ lọc." in client.get("/gmail?q=khong-co").text


def test_fifty_rows_per_page(app: FastAPI, client: TestClient) -> None:
    for i in range(60):
        add_account(app, f"u{i:02d}@gmail.com")

    assert len(rows(client.get("/gmail").text)) == 50
    assert len(rows(client.get("/gmail?page=2").text)) == 10


def test_htmx_returns_only_the_table_and_its_count(app: FastAPI, client: TestClient) -> None:
    add_account(app, "mot@gmail.com")
    add_account(app, "hai@gmail.com")

    html = client.get("/gmail", headers=HX_TABLE).text

    assert "<html" not in html and len(rows(html)) == 2
    assert '<p class="tbl-meta" data-total="2">2 tài khoản</p>' in html


def test_people_without_gmail_view_see_no_menu_and_get_403(
    make_user: MakeUser, client_with
) -> None:  # type: ignore[no-untyped-def]
    nobody = client_with()

    assert nobody.get("/gmail").status_code == 403
    assert 'href="/gmail"' not in nobody.get("/").text


def test_the_buttons_follow_the_permissions(app: FastAPI, client_with) -> None:  # type: ignore[no-untyped-def]
    add_account(app, "ban.hang@gmail.com", totp_secret=RFC_SECRET)
    viewer = client_with("gmail.view")
    editor = client_with("gmail.view", "gmail.manage")
    revealer = client_with("gmail.view", "gmail.reveal")

    page = viewer.get("/gmail").text
    assert 'href="/gmail"' in viewer.get("/").text and rows(page) == ["ban.hang@gmail.com"]
    assert not re.search(r"/gmail/\d+/(login|edit)", page) and "add-gmail" not in page
    page = editor.get("/gmail").text
    assert re.search(r"/gmail/\d+/edit", page) and "add-gmail" in page
    assert not re.search(r"/gmail/\d+/login", page)
    page = revealer.get("/gmail").text
    assert re.search(r"/gmail/\d+/login", page) and "add-gmail" not in page
    assert not re.search(r"/gmail/\d+/edit", page)


# ---------- D38: the Cookie column ----------

COOKIE = "c_user=100012345678; xs=12%3Abi-mat-cookie"


def test_with_reveal_the_cookie_shows_16_characters_and_a_copy_button(
    app: FastAPI, client: TestClient
) -> None:
    account_id = add_account(app, "a@gmail.com", cookie=COOKIE)
    add_account(app, "b@gmail.com")

    html = client.get("/gmail").text

    row = html.split('data-gmail-row="a@gmail.com"')[1].split("</tr>")[0]
    assert '<code class="cookie-preview">c_user=100012345…</code>' in row
    assert f'<span hidden id="gmail-cookie-{account_id}">{COOKIE}</span>' in row
    assert f'data-copy="#gmail-cookie-{account_id}"' in row
    assert 'aria-label="Sao chép cookie của a@gmail.com"' in row
    other = html.split('data-gmail-row="b@gmail.com"')[1].split("</tr>")[0]
    assert '<span class="dash">—</span>' in other and "gmail-cookie-" not in other


def test_a_short_cookie_has_no_ellipsis(app: FastAPI, client: TestClient) -> None:
    add_account(app, "a@gmail.com", cookie="c_user=1")

    assert '<code class="cookie-preview">c_user=1</code>' in client.get("/gmail").text


def test_without_reveal_the_cookie_column_only_says_there_is_one(
    app: FastAPI,
    client_with,  # type: ignore[no-untyped-def]
) -> None:
    add_account(app, "a@gmail.com", cookie=COOKIE)

    html = client_with("gmail.view").get("/gmail").text

    row = html.split('data-gmail-row="a@gmail.com"')[1].split("</tr>")[0]
    assert '<span class="chip">Có</span>' in row
    assert "c_user" not in html and "bi-mat-cookie" not in html and "gmail-cookie-" not in html


def test_the_table_reload_keeps_the_cookie_column(app: FastAPI, client: TestClient) -> None:
    account_id = add_account(app, "a@gmail.com", cookie=COOKIE)

    html = client.get("/gmail", headers=HX_TABLE).text

    assert f'data-copy="#gmail-cookie-{account_id}"' in html


def test_the_2fa_filter_still_works(app: FastAPI, client: TestClient) -> None:
    add_account(app, "mot@gmail.com", totp_secret=RFC_SECRET, cookie=COOKIE)
    add_account(app, "hai@gmail.com")

    assert rows(client.get("/gmail?totp=yes").text) == ["mot@gmail.com"]
    assert rows(client.get("/gmail?totp=no").text) == ["hai@gmail.com"]
