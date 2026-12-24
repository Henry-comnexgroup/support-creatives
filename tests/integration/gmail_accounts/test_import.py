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
