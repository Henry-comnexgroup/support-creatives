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
    assert "Đang dùng" in html and "khoi.phuc@example.com" in html and "mua ngày 24/12" in html
    assert '<span class="chip">Có</span>' in html
    assert 'href="/gmail"' in html


def test_an_account_without_2fa_shows_a_dash(app: FastAPI, client: TestClient) -> None:
    add_account(app)

    html = client.get("/gmail").text

    assert "Chưa dùng" in html and '<span class="chip">Có</span>' not in html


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
