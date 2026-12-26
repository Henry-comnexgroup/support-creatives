import json

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.modules.gmail_accounts import service
from app.modules.gmail_accounts.models import GmailAccount
from tests.integration.gmail_accounts.conftest import add_account

HX = {"HX-Request": "true", "HX-Target": "panel-body"}
PASTE = "\n".join(
    [
        "a@gmail.com|mat-khau-1",
        "b@gmail.com:mat-khau-2",
        "c@gmail.com\tmat|khau|3",
        "a@gmail.com|mat-khau-lai",  # duplicate of line 1
        "khong-phai-email|mat-khau-bi-mat-5",
        "d@gmail.com",
    ]
)


def passwords(app: FastAPI) -> dict[str, str]:
    with app.state.sessionmaker() as db:
        return {
            a.email: service.reveal(app.state.cipher, a).password
            for a in db.scalars(select(GmailAccount))
        }


def test_import_panel_explains_the_format(client: TestClient) -> None:
    html = client.get("/gmail/import", headers=HX).text

    assert 'id="panel-title"' in html and "Nhập danh sách tài khoản Gmail" in html
    assert '<textarea id="f-text" name="text"' in html and "email|mật khẩu" in html
    assert "5.000" in html


def test_six_lines_add_three_skip_one_and_report_two(app: FastAPI, client: TestClient) -> None:
    response = client.post("/gmail/import", data={"text": PASTE}, headers=HX)

    assert response.status_code == 200
    html = response.text
    assert 'data-import-added="3"' in html and 'data-import-duplicates="1"' in html
    assert "Dòng 5:" in html and "Dòng 6:" in html and "Dòng 4:" not in html
    assert passwords(app) == {
        "a@gmail.com": "mat-khau-1",
        "b@gmail.com": "mat-khau-2",
        "c@gmail.com": "mat|khau|3",  # a password with the separator in it is kept whole
    }
    events = json.loads(response.headers["HX-Trigger"])
    assert events["gmailChanged"] is True
    assert events["sc:toast"]["message"] == "Đã thêm 3 tài khoản."


def test_the_result_never_prints_a_password(client: TestClient) -> None:
    html = client.post("/gmail/import", data={"text": PASTE}, headers=HX).text

    for password in ("mat-khau-1", "mat-khau-2", "mat|khau|3", "mat-khau-lai", "mat-khau-bi-mat-5"):
        assert password not in html


def test_an_existing_email_is_never_overwritten(app: FastAPI, client: TestClient) -> None:
    add_account(app, "a@gmail.com", password="mat-khau-cu")

    html = client.post("/gmail/import", data={"text": "A@gmail.com|moi"}, headers=HX).text

    assert 'data-import-added="0"' in html and 'data-import-duplicates="1"' in html
    assert passwords(app) == {"a@gmail.com": "mat-khau-cu"}


def test_an_empty_paste_is_refused_in_the_panel(client: TestClient) -> None:
    response = client.post("/gmail/import", data={"text": "  \n "}, headers=HX)

    assert response.status_code == 422 and "Dán ít nhất một dòng" in response.text


def test_more_than_5000_lines_adds_nothing(app: FastAPI, client: TestClient) -> None:
    text = "\n".join(f"u{i}@gmail.com|p" for i in range(5001))

    response = client.post("/gmail/import", data={"text": text}, headers=HX)

    assert response.status_code == 422 and "5.000" in response.text
    assert passwords(app) == {}


def test_a_paste_that_is_all_comments_adds_nothing_and_says_so(client: TestClient) -> None:
    response = client.post("/gmail/import", data={"text": "# chỉ có ghi chú"}, headers=HX)

    assert response.status_code == 200 and 'data-import-added="0"' in response.text
    assert json.loads(response.headers["HX-Trigger"])["sc:toast"]["tone"] == "info"


def test_only_gmail_manage_may_import(app: FastAPI, client_with) -> None:  # type: ignore[no-untyped-def]
    for client in (client_with("gmail.view"), client_with("gmail.view", "gmail.reveal")):
        assert client.get("/gmail/import", headers=HX).status_code == 403
        assert client.post("/gmail/import", data={"text": PASTE}, headers=HX).status_code == 403

    assert passwords(app) == {}


# ---------- D35: the status of the new accounts ----------


def statuses(app: FastAPI) -> dict[str, str]:
    with app.state.sessionmaker() as db:
        return {a.email: a.status for a in db.scalars(select(GmailAccount))}


def test_the_panel_offers_the_status_of_the_new_accounts_active_first(
    client: TestClient,
) -> None:
    html = client.get("/gmail/import", headers=HX).text

    assert '<select id="f-import-status" name="status"' in html
    assert '<option value="active" selected>Đang dùng</option>' in html
    for status in ("new", "verify", "disabled"):
        assert f'<option value="{status}">' in html
    assert "dấu cách" in html  # D35: `email  password` is read too


def test_new_accounts_are_active_unless_another_status_is_chosen(
    app: FastAPI, client: TestClient
) -> None:
    client.post("/gmail/import", data={"text": "a@gmail.com  mk-1"}, headers=HX)
    client.post("/gmail/import", data={"text": "b@gmail.com mk-2", "status": "verify"}, headers=HX)

    assert statuses(app) == {"a@gmail.com": "active", "b@gmail.com": "verify"}


def test_a_duplicate_keeps_its_status(app: FastAPI, client: TestClient) -> None:
    add_account(app, "a@gmail.com")

    client.post("/gmail/import", data={"text": "a@gmail.com|x", "status": "disabled"}, headers=HX)

    assert statuses(app) == {"a@gmail.com": "new"}


def test_an_unknown_status_is_refused_and_nothing_is_added(
    app: FastAPI, client: TestClient
) -> None:
    response = client.post(
        "/gmail/import", data={"text": "a@gmail.com|x", "status": "abc"}, headers=HX
    )

    assert response.status_code == 422 and "Trạng thái không hợp lệ" in response.text
    assert statuses(app) == {}


def test_the_service_defaults_to_active(app: FastAPI) -> None:
    with app.state.sessionmaker() as db:
        service.import_accounts(db, app.state.cipher, "a@gmail.com|x")
        service.import_accounts(db, app.state.cipher, "b@gmail.com|x", status="new")

    assert statuses(app) == {"a@gmail.com": "active", "b@gmail.com": "new"}


def test_the_add_form_still_starts_at_new(client: TestClient) -> None:
    html = client.get("/gmail/new", headers=HX).text

    assert '<option value="new" selected>' in html


# ---------- D38: email|password|code|cookie ----------

COOKIE = "c_user=1000123; xs=12%3Abi-mat"


def stored(app: FastAPI, email: str) -> GmailAccount:
    with app.state.sessionmaker() as db:
        account = db.scalars(select(GmailAccount).where(GmailAccount.email == email)).one()
        db.expunge(account)
        return account


def code_and_cookie(app: FastAPI, email: str) -> tuple[str, str]:
    account = stored(app, email)
    cipher = app.state.cipher
    plain = [
        cipher.decrypt(t) if t else ""
        for t in (account.extra_code_encrypted, account.cookies_encrypted)
    ]
    return plain[0], plain[1]


def test_a_four_column_line_stores_the_code_and_the_cookie_encrypted(
    app: FastAPI, client: TestClient
) -> None:
    text = f"a@gmail.com|mk-1|MA-9|{COOKIE}\nb@gmail.com|mk-2||\nc@gmail.com  mk-3"

    response = client.post("/gmail/import", data={"text": text}, headers=HX)

    html = response.text
    assert 'data-import-added="3"' in html and 'data-import-with-cookie="1"' in html
    assert "(1 có cookie)" in html and 'data-import-updated="0"' in html
    assert passwords(app) == {"a@gmail.com": "mk-1", "b@gmail.com": "mk-2", "c@gmail.com": "mk-3"}
    assert code_and_cookie(app, "a@gmail.com") == ("MA-9", COOKIE)
    account = stored(app, "a@gmail.com")
    assert "MA-9" not in account.extra_code_encrypted and "bi-mat" not in account.cookies_encrypted
    assert account.cookie_state == "untried" and account.cookie_tried_at is None
    assert code_and_cookie(app, "b@gmail.com") == ("", "")
    assert stored(app, "b@gmail.com").cookie_state == ""
    assert "MA-9" not in html and "bi-mat" not in html


def test_a_stored_account_gets_the_code_and_cookie_of_its_line(
    app: FastAPI, client: TestClient
) -> None:
    add_account(app, "a@gmail.com", password="mat-khau-cu", status="verify")
    with app.state.sessionmaker() as db:
        account = db.scalars(select(GmailAccount)).one()
        account.cookie_state = "dead"
        db.commit()

    response = client.post(
        "/gmail/import", data={"text": f"a@gmail.com|moi|MA-1|{COOKIE}"}, headers=HX
    )

    html = response.text
    assert 'data-import-added="0"' in html and 'data-import-updated="1"' in html
    assert 'data-import-duplicates="0"' in html
    assert passwords(app) == {"a@gmail.com": "mat-khau-cu"}  # the password is never replaced
    assert statuses(app) == {"a@gmail.com": "verify"}
    assert code_and_cookie(app, "a@gmail.com") == ("MA-1", COOKIE)
    assert stored(app, "a@gmail.com").cookie_state == "untried"  # a new cookie gets its own try
    toast = json.loads(response.headers["HX-Trigger"])["sc:toast"]
    assert toast["message"] == "Đã thêm 0 tài khoản. Cập nhật mã/cookie cho 1 tài khoản."
    assert toast["tone"] == "success"


def test_an_empty_column_keeps_what_is_stored(app: FastAPI, client: TestClient) -> None:
    client.post("/gmail/import", data={"text": f"a@gmail.com|mk|MA-1|{COOKIE}"}, headers=HX)

    client.post("/gmail/import", data={"text": "a@gmail.com|mk|MA-2|"}, headers=HX)
    assert code_and_cookie(app, "a@gmail.com") == ("MA-2", COOKIE)

    client.post("/gmail/import", data={"text": "a@gmail.com|mk||c_user=2"}, headers=HX)
    assert code_and_cookie(app, "a@gmail.com") == ("MA-2", "c_user=2")


def test_a_stored_account_and_a_line_without_code_or_cookie_is_a_duplicate(
    app: FastAPI, client: TestClient
) -> None:
    client.post("/gmail/import", data={"text": f"a@gmail.com|mk|MA-1|{COOKIE}"}, headers=HX)

    html = client.post("/gmail/import", data={"text": "a@gmail.com|mk||"}, headers=HX).text

    assert 'data-import-duplicates="1"' in html and 'data-import-updated="0"' in html
    assert code_and_cookie(app, "a@gmail.com") == ("MA-1", COOKIE)


def test_a_line_with_a_bad_cookie_saves_nothing_and_shows_only_the_email(
    app: FastAPI, client: TestClient
) -> None:
    html = client.post(
        "/gmail/import", data={"text": "a@gmail.com|mk-bi-mat|MA-BI-MAT|khong-doc-duoc"}, headers=HX
    ).text

    assert (
        'data-import-added="0"' in html and "Dòng 1:" in html and "<code>a@gmail.com</code>" in html
    )
    assert "Không đọc được cookie" in html
    assert not any(secret in html for secret in ("mk-bi-mat", "MA-BI-MAT", "khong-doc-duoc"))
    assert passwords(app) == {}


def test_only_new_accounts_go_to_the_extensions(app: FastAPI) -> None:
    add_account(app, "a@gmail.com")

    with app.state.sessionmaker() as db:
        result = service.import_accounts(
            db, app.state.cipher, f"a@gmail.com|x|M|{COOKIE}\nb@gmail.com|y|M|{COOKIE}"
        )

    assert (result.added, result.updated, result.added_with_cookie) == (1, 1, 1)
    assert result.added_ids == [stored(app, "b@gmail.com").id]


def test_the_panel_explains_the_four_column_form(client: TestClient) -> None:
    html = client.get("/gmail/import", headers=HX).text

    assert "email|mật khẩu|mã|cookie" in html
    assert "không được chứa" in html  # the password of a four-column line may not hold |


def test_pasting_the_same_line_again_changes_nothing(app: FastAPI, client: TestClient) -> None:
    line = f"a@gmail.com|mk|MA-1|{COOKIE}"
    client.post("/gmail/import", data={"text": line}, headers=HX)
    with app.state.sessionmaker() as db:
        account = db.scalars(select(GmailAccount)).one()
        account.cookie_state = "dead"  # its one try is over
        db.commit()

    html = client.post("/gmail/import", data={"text": line}, headers=HX).text

    assert 'data-import-duplicates="1"' in html and 'data-import-updated="0"' in html
    assert stored(app, "a@gmail.com").cookie_state == "dead"  # not offered for a second try


def test_a_changed_code_alone_updates_and_keeps_the_cookies_try(
    app: FastAPI, client: TestClient
) -> None:
    client.post("/gmail/import", data={"text": f"a@gmail.com|mk|MA-1|{COOKIE}"}, headers=HX)
    with app.state.sessionmaker() as db:
        account = db.scalars(select(GmailAccount)).one()
        account.cookie_state = "used"
        db.commit()

    html = client.post(
        "/gmail/import", data={"text": f"a@gmail.com|mk|MA-2|{COOKIE}"}, headers=HX
    ).text

    assert 'data-import-updated="1"' in html
    assert code_and_cookie(app, "a@gmail.com") == ("MA-2", COOKIE)
    assert stored(app, "a@gmail.com").cookie_state == "used"


def test_the_users_three_column_lines_import_with_their_cookie(
    app: FastAPI, client: TestClient
) -> None:
    seller = "hatch_sess=s1; datr=d1; dpr=2; wd=1280x720"
    text = f"a@gmail.com|mk-1|{seller}\nb@gmail.com|mk|2"  # the second keeps `mk|2` whole

    html = client.post("/gmail/import", data={"text": text}, headers=HX).text

    assert 'data-import-added="2"' in html and 'data-import-with-cookie="1"' in html
    assert passwords(app) == {"a@gmail.com": "mk-1", "b@gmail.com": "mk|2"}
    assert code_and_cookie(app, "a@gmail.com") == ("", seller)
    assert stored(app, "a@gmail.com").cookie_state == "untried"
