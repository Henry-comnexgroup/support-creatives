import json
import re
from datetime import UTC, datetime

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.modules.gmail_accounts import service
from app.modules.gmail_accounts.models import GmailAccount
from tests.integration.gmail_accounts.conftest import RFC_SECRET, add_account

HX = {"HX-Request": "true", "HX-Target": "panel-body"}
FORM = {
    "email": "Ban.Hang@gmail.com",
    "password": "mat-khau-bi-mat",
    "recovery_email": "khoi.phuc@example.com",
    "recovery_phone": "+84 912 345 678",
    "totp_secret": "gezd gnbv " + RFC_SECRET[8:],
    "backup_codes": "ma-du-phong-1234",
    "status": "active",
    "notes": "mua ngày 24/12",
}
SECRETS = ("mat-khau-bi-mat", RFC_SECRET, "ma-du-phong-1234")


def stored(app: FastAPI, email: str = "ban.hang@gmail.com") -> GmailAccount | None:
    with app.state.sessionmaker() as db:
        return db.scalar(select(GmailAccount).where(GmailAccount.email == email))


def create(client: TestClient, **changes: str) -> None:
    client.post("/gmail", data=FORM | changes, headers=HX)


def test_new_panel_and_create(app: FastAPI, client: TestClient) -> None:
    panel = client.get("/gmail/new", headers=HX).text
    response = client.post("/gmail", data=FORM, headers=HX)

    assert 'id="panel-title"' in panel and "Thêm tài khoản Gmail" in panel
    assert all(f'value="{s}"' in panel for s in ("new", "active", "verify", "disabled"))
    assert 'class="form-row even"' in panel  # two equal columns: a phone number needs the room
    assert response.status_code == 200
    events = json.loads(response.headers["HX-Trigger"])
    assert events["sc:panel-close"] is True and events["gmailChanged"] is True
    account = stored(app)
    assert account is not None and account.status == "active"
    assert account.recovery_email == "khoi.phuc@example.com"
    for token in (account.password_encrypted, account.totp_secret_encrypted):
        assert not any(secret in token for secret in SECRETS)
    secrets = service.reveal(app.state.cipher, account)
    assert (secrets.password, secrets.totp_secret, secrets.backup_codes) == SECRETS


def test_validation_errors_come_back_in_the_panel_without_secrets(client: TestClient) -> None:
    response = client.post("/gmail", data=FORM | {"email": "sai"}, headers=HX)

    assert response.status_code == 422
    assert "Email không hợp lệ." in response.text
    assert 'value="sai"' in response.text and 'value="khoi.phuc@example.com"' in response.text
    assert not any(secret in response.text for secret in SECRETS)


def test_a_bad_2fa_key_is_reported_on_its_own_field(client: TestClient) -> None:
    response = client.post("/gmail", data=FORM | {"totp_secret": "123!"}, headers=HX)

    assert response.status_code == 422 and "dạng base32" in response.text


def test_a_duplicate_email_is_refused(app: FastAPI, client: TestClient) -> None:
    create(client)

    response = client.post("/gmail", data=FORM, headers=HX)

    assert response.status_code == 422 and "Email này đã có trong danh sách." in response.text


def test_the_edit_panel_never_carries_secrets_but_says_they_are_saved(
    app: FastAPI, client: TestClient
) -> None:
    create(client)
    account = stored(app)

    panel = client.get(f"/gmail/{account.id}/edit", headers=HX).text  # type: ignore[union-attr]

    assert not any(secret in panel for secret in SECRETS)
    assert panel.count("Đã lưu") == 3
    assert 'name="clear_totp"' in panel and 'name="clear_backup_codes"' in panel
    assert 'value="ban.hang@gmail.com"' in panel and 'value="active" selected' in panel


def test_the_edit_panel_of_a_bare_account_has_no_saved_notes_or_clear_boxes(
    app: FastAPI, client: TestClient
) -> None:
    account_id = add_account(app)

    panel = client.get(f"/gmail/{account_id}/edit", headers=HX).text

    assert "Đã lưu" in panel  # the password is always saved
    assert panel.count("Đã lưu") == 1
    assert "clear_totp" not in panel and "clear_backup_codes" not in panel


def test_edit_keeps_every_secret_left_blank(app: FastAPI, client: TestClient) -> None:
    create(client)
    account = stored(app)

    response = client.post(
        f"/gmail/{account.id}",  # type: ignore[union-attr]
        data=FORM | {"password": "", "totp_secret": "", "backup_codes": "", "notes": "đổi"},
        headers=HX,
    )

    assert response.status_code == 200
    saved = stored(app)
    secrets = service.reveal(app.state.cipher, saved)  # type: ignore[arg-type]
    assert (secrets.password, secrets.totp_secret, secrets.backup_codes) == SECRETS
    assert saved.notes == "đổi"  # type: ignore[union-attr]


def test_the_clear_box_drops_only_the_2fa_key(app: FastAPI, client: TestClient) -> None:
    create(client)
    account = stored(app)

    client.post(
        f"/gmail/{account.id}",  # type: ignore[union-attr]
        data=FORM | {"password": "", "totp_secret": "", "backup_codes": "", "clear_totp": "1"},
        headers=HX,
    )

    saved = stored(app)
    assert not saved.has_totp and saved.has_backup_codes  # type: ignore[union-attr]
    assert "mat-khau" not in client.get("/gmail?totp=yes").text
    assert "data-gmail-row" not in client.get("/gmail?totp=yes").text


def test_a_validation_error_on_edit_keeps_the_panel_and_the_stored_secrets(
    app: FastAPI, client: TestClient
) -> None:
    create(client)
    account = stored(app)

    response = client.post(
        f"/gmail/{account.id}",  # type: ignore[union-attr]
        data=FORM | {"password": "", "totp_secret": "", "backup_codes": "", "recovery_email": "x"},
        headers=HX,
    )

    assert response.status_code == 422 and "Email khôi phục không hợp lệ." in response.text
    assert response.text.count("Đã lưu") == 3
    assert service.reveal(app.state.cipher, stored(app)).password == SECRETS[0]  # type: ignore[arg-type]


def test_only_gmail_manage_may_change_accounts(app: FastAPI, client_with) -> None:  # type: ignore[no-untyped-def]
    account_id = add_account(app)
    for client in (client_with("gmail.view"), client_with("gmail.view", "gmail.reveal")):
        assert client.get("/gmail/new", headers=HX).status_code == 403
        assert client.post("/gmail", data=FORM, headers=HX).status_code == 403
        assert client.get(f"/gmail/{account_id}/edit", headers=HX).status_code == 403
        assert client.post(f"/gmail/{account_id}", data=FORM, headers=HX).status_code == 403
        assert client.post(f"/gmail/{account_id}/delete").status_code == 403

    assert stored(app).notes == ""  # type: ignore[union-attr]


def test_delete_one(app: FastAPI, client: TestClient, in_use: set[int]) -> None:
    account_id = add_account(app)
    in_use.add(account_id)

    refused = client.post(f"/gmail/{account_id}/delete", headers={"HX-Request": "true"})
    in_use.clear()
    deleted = client.post(f"/gmail/{account_id}/delete", headers={"HX-Request": "true"})

    assert refused.status_code == 409
    assert "1 profile" in json.loads(refused.headers["HX-Trigger"])["sc:toast"]["message"]
    assert deleted.status_code == 200 and stored(app) is None
    assert json.loads(deleted.headers["HX-Trigger"])["gmailChanged"] is True


def test_missing_account_is_404(client: TestClient) -> None:
    assert client.get("/gmail/999/edit", headers=HX).status_code == 404
    assert client.post("/gmail/999", data=FORM, headers=HX).status_code == 404
    assert client.post("/gmail/999/delete").status_code == 404
    assert re.search("404", str(client.get("/gmail/999/edit").status_code))


# ---------- D34: the optional fields fold away in the add panel ----------


def test_the_add_panel_folds_the_optional_fields(client: TestClient) -> None:
    page = client.get("/gmail/new", headers=HX).text
    assert '<details class="more">' in page
    folded = page.split('<details class="more">')[1].split("</details>")[0]
    assert "Thông tin khác" in folded
    for name in (
        "recovery_email",
        "recovery_phone",
        "totp_secret",
        "backup_codes",
        "status",
        "notes",
    ):
        assert f'name="{name}"' in folded
    assert 'name="email"' not in folded
    assert 'name="password"' not in folded


def test_an_error_inside_opens_the_fold(client: TestClient) -> None:
    response = client.post("/gmail", data=FORM | {"recovery_phone": "abc"}, headers=HX)
    assert response.status_code == 422
    assert '<details class="more" open>' in response.text


def test_an_error_outside_keeps_the_fold_closed(client: TestClient) -> None:
    response = client.post("/gmail", data=FORM | {"email": "khong-hop-le"}, headers=HX)
    assert response.status_code == 422
    assert '<details class="more">' in response.text


def test_the_edit_panel_does_not_fold(app: FastAPI, client: TestClient) -> None:
    account_id = add_account(app, "a@gmail.com")
    page = client.get(f"/gmail/{account_id}/edit", headers=HX).text
    assert "<details" not in page
    assert 'name="recovery_phone"' in page


# ---------- D38: the pasted code and the Muse cookie ----------

COOKIE = "c_user=1000123; xs=12%3Abi-mat-cookie"


def code_and_cookie(app: FastAPI) -> tuple[str, str]:
    secrets = service.reveal(app.state.cipher, stored(app))  # type: ignore[arg-type]
    return secrets.extra_code, secrets.cookie


def test_create_keeps_the_code_and_the_cookie_encrypted_and_untried(
    app: FastAPI, client: TestClient
) -> None:
    response = client.post(
        "/gmail", data=FORM | {"extra_code": " MA-BI-MAT ", "cookie": f" {COOKIE} "}, headers=HX
    )

    assert response.status_code == 200
    account = stored(app)
    assert code_and_cookie(app) == ("MA-BI-MAT", COOKIE)
    assert "MA-BI-MAT" not in account.extra_code_encrypted  # type: ignore[union-attr]
    assert account.cookie_state == "untried" and account.cookie_tried_at is None  # type: ignore[union-attr]

    panel = client.get(f"/gmail/{account.id}/edit", headers=HX).text  # type: ignore[union-attr]
    assert "Đã lưu 2 cookie · Chưa thử. Để trống nếu không đổi." in panel
    assert panel.count("Đã lưu") == 5  # password, 2FA, backup codes, code, cookie
    assert 'name="clear_extra_code"' in panel and 'name="clear_cookie"' in panel
    assert "MA-BI-MAT" not in panel and "bi-mat-cookie" not in panel


def test_the_cookie_note_says_how_its_try_went(app: FastAPI, client: TestClient) -> None:
    create(client, cookie=COOKIE)
    with app.state.sessionmaker() as db:
        account = db.scalars(select(GmailAccount)).one()
        account.cookie_state = "dead"
        account.cookie_tried_at = datetime(2026, 12, 26, 7, 30, tzinfo=UTC)
        db.commit()
        account_id = account.id

    panel = client.get(f"/gmail/{account_id}/edit", headers=HX).text

    assert "Đã lưu 2 cookie · Không vào được Muse lúc 26/12/2026 14:30." in panel


def test_a_new_cookie_starts_untried_again_and_blank_keeps_it(
    app: FastAPI, client: TestClient
) -> None:
    create(client, extra_code="MA-1", cookie=COOKIE)
    with app.state.sessionmaker() as db:
        account = db.scalars(select(GmailAccount)).one()
        account.cookie_state = "used"
        account.cookie_tried_at = datetime(2026, 12, 26, tzinfo=UTC)
        db.commit()
        account_id = account.id
    blank = {"password": "", "totp_secret": "", "backup_codes": ""}

    client.post(f"/gmail/{account_id}", data=FORM | blank, headers=HX)
    assert code_and_cookie(app) == ("MA-1", COOKIE) and stored(app).cookie_state == "used"  # type: ignore[union-attr]

    client.post(f"/gmail/{account_id}", data=FORM | blank | {"cookie": "c_user=2"}, headers=HX)
    account = stored(app)
    assert code_and_cookie(app) == ("MA-1", "c_user=2")
    assert account.cookie_state == "untried" and account.cookie_tried_at is None  # type: ignore[union-attr]


def test_the_clear_boxes_drop_the_code_and_the_cookie(app: FastAPI, client: TestClient) -> None:
    create(client, extra_code="MA-1", cookie=COOKIE)
    account_id = stored(app).id  # type: ignore[union-attr]
    assert code_and_cookie(app) == ("MA-1", COOKIE)
    blank = {"password": "", "totp_secret": "", "backup_codes": ""}

    client.post(
        f"/gmail/{account_id}",
        data=FORM | blank | {"clear_extra_code": "1", "clear_cookie": "1"},
        headers=HX,
    )

    account = stored(app)
    assert not account.has_extra_code and not account.has_cookie  # type: ignore[union-attr]
    assert account.cookie_state == ""  # type: ignore[union-attr]
    assert account.has_totp  # type: ignore[union-attr]


def test_a_bad_cookie_or_long_code_is_refused_on_its_field_without_echo(
    app: FastAPI, client: TestClient
) -> None:
    response = client.post(
        "/gmail",
        data=FORM | {"cookie": "khong-doc-duoc-bi-mat", "extra_code": "m" * 501},
        headers=HX,
    )

    assert response.status_code == 422
    assert "Không đọc được cookie" in response.text and "Mã tối đa 500 ký tự." in response.text
    assert "khong-doc-duoc-bi-mat" not in response.text and "m" * 501 not in response.text
    assert '<details class="more" open>' in response.text
    assert stored(app) is None


def test_the_add_panel_folds_the_code_and_the_cookie(client: TestClient) -> None:
    page = client.get("/gmail/new", headers=HX).text
    folded = page.split('<details class="more">')[1].split("</details>")[0]

    assert 'name="extra_code"' in folded and 'type="password"' in folded
    assert '<textarea id="f-cookie" name="cookie"' in folded
    assert "Mã kèm theo" in folded and "Cookie Muse" in folded
