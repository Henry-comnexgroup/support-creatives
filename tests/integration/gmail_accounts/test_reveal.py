import re

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.modules.gmail_accounts import totp
from tests.integration.gmail_accounts.conftest import RFC_SECRET, add_account

HX = {"HX-Request": "true", "HX-Target": "panel-body"}


@pytest.fixture
def full_account(app: FastAPI) -> int:
    return add_account(
        app,
        "ban.hang@gmail.com",
        password="mat-khau-bi-mat",
        recovery_email="khoi.phuc@example.com",
        recovery_phone="+84 912 345 678",
        totp_secret=RFC_SECRET,
        backup_codes="1111 2222\n3333 4444",
    )


@pytest.fixture
def at_59_seconds(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(totp, "now", lambda: 59.0)


def test_login_panel_has_everything_needed_to_sign_in(
    client: TestClient, full_account: int, at_59_seconds: None
) -> None:
    response = client.get(f"/gmail/{full_account}/login", headers=HX)

    assert response.status_code == 200
    html = response.text
    assert response.headers["cache-control"] == "no-store"
    assert "Đăng nhập ban.hang@gmail.com" in html
    for value in (
        "ban.hang@gmail.com",
        "mat-khau-bi-mat",
        "khoi.phuc@example.com",
        "+84 912 345 678",
        "1111 2222\n3333 4444",
    ):
        assert value in html
    assert '<code id="gmail-totp-code"' in html and ">287082<" in html
    assert 'data-countdown="1"' in html
    assert html.count("data-copy=") >= 6  # email, password, recovery email + phone, codes, 2FA


def test_the_2fa_box_comes_back_after_the_period_ends(
    client: TestClient, full_account: int, at_59_seconds: None
) -> None:
    html = client.get(f"/gmail/{full_account}/login", headers=HX).text

    # 1 s left plus a 300 ms margin so the refresh lands just after the code changes
    assert f'hx-get="/gmail/{full_account}/totp"' in html
    assert 'hx-trigger="load delay:1300ms"' in html and 'hx-swap="outerHTML"' in html


def test_totp_box_follows_the_clock(
    client: TestClient, full_account: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(totp, "now", lambda: 59.0)
    first = client.get(f"/gmail/{full_account}/totp", headers=HX)
    monkeypatch.setattr(totp, "now", lambda: 1111111109.0)
    later = client.get(f"/gmail/{full_account}/totp", headers=HX)

    assert ">287082<" in first.text and 'data-countdown="1"' in first.text
    assert ">081804<" in later.text and 'data-countdown="1"' in later.text
    assert first.headers["cache-control"] == later.headers["cache-control"] == "no-store"
    assert "<html" not in first.text and RFC_SECRET not in first.text


def test_the_box_shows_six_digits_and_whole_seconds(client: TestClient, full_account: int) -> None:
    html = client.get(f"/gmail/{full_account}/totp", headers=HX).text

    assert re.search(r'<code id="gmail-totp-code"[^>]*>\d{6}</code>', html)
    assert 1 <= int(re.search(r'data-countdown="(\d+)"', html).group(1)) <= 30  # type: ignore[union-attr]


def test_an_account_without_a_2fa_key_has_no_code_box(app: FastAPI, client: TestClient) -> None:
    account_id = add_account(app, "khong.2fa@gmail.com")

    panel = client.get(f"/gmail/{account_id}/login", headers=HX)

    assert panel.status_code == 200
    assert "gmail-totp" not in panel.text and f"/gmail/{account_id}/totp" not in panel.text
    assert "mat-khau-1" in panel.text
    assert client.get(f"/gmail/{account_id}/totp", headers=HX).status_code == 404


def test_optional_rows_only_appear_when_there_is_a_value(app: FastAPI, client: TestClient) -> None:
    account_id = add_account(app, "tron.vo@gmail.com")

    html = client.get(f"/gmail/{account_id}/login", headers=HX).text

    for absent in ("gmail-recovery-email", "gmail-recovery-phone", "gmail-backup-codes"):
        assert absent not in html


def test_without_gmail_reveal_both_are_403(
    app: FastAPI,
    full_account: int,
    client_with,  # type: ignore[no-untyped-def]
) -> None:
    editor = client_with("gmail.view", "gmail.manage")

    for path in ("login", "totp"):
        response = editor.get(f"/gmail/{full_account}/{path}", headers=HX)
        assert response.status_code == 403
        assert "mat-khau-bi-mat" not in response.text and "287082" not in response.text


def test_a_reveal_only_person_can_open_it(full_account: int, client_with) -> None:  # type: ignore[no-untyped-def]
    revealer = client_with("gmail.view", "gmail.reveal")

    assert revealer.get(f"/gmail/{full_account}/login", headers=HX).status_code == 200
    assert revealer.get(f"/gmail/{full_account}/totp", headers=HX).status_code == 200


def test_unknown_account_is_404(client: TestClient) -> None:
    assert client.get("/gmail/999/login", headers=HX).status_code == 404
    assert client.get("/gmail/999/totp", headers=HX).status_code == 404


def test_copy_has_a_fallback_for_pages_served_over_plain_http(client: TestClient) -> None:
    script = client.get("/static/js/app.js").text

    assert "execCommand" in script and "isSecureContext" in script
    assert "[data-countdown]" in script


def test_an_editor_without_reveal_can_edit_but_sees_no_secret_anywhere(
    app: FastAPI,
    full_account: int,
    client_with,  # type: ignore[no-untyped-def]
) -> None:
    editor = client_with("gmail.view", "gmail.manage")

    panel = editor.get(f"/gmail/{full_account}/edit", headers=HX)
    saved = editor.post(
        f"/gmail/{full_account}",
        data={"email": "ban.hang@gmail.com", "status": "verify", "notes": "đã sửa"},
        headers=HX,
    )
    page = editor.get("/gmail")

    assert panel.status_code == 200 and "mat-khau-bi-mat" not in panel.text
    assert saved.status_code == 200
    assert "Cần xác minh" in page.text and "đã sửa" in page.text
    assert not re.search(r"/gmail/\d+/login", page.text)
    assert RFC_SECRET not in page.text and "mat-khau-bi-mat" not in page.text


def test_the_login_panel_shows_the_code_but_never_the_cookie(
    app: FastAPI, client: TestClient
) -> None:
    account_id = add_account(
        app, "ma@gmail.com", extra_code="MA-KEM-THEO", cookie="c_user=1; xs=cookie-bi-mat"
    )

    html = client.get(f"/gmail/{account_id}/login", headers=HX).text

    assert "Mã kèm theo" in html and '<code id="gmail-extra-code">MA-KEM-THEO</code>' in html
    assert 'data-copy="#gmail-extra-code"' in html
    assert "cookie-bi-mat" not in html


def test_no_code_row_without_a_code(app: FastAPI, client: TestClient) -> None:
    account_id = add_account(app, "tron@gmail.com")

    assert "gmail-extra-code" not in client.get(f"/gmail/{account_id}/login", headers=HX).text
