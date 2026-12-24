import json
import re

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.modules.gmail_accounts.models import GmailAccount
from tests.integration.gmail_accounts.conftest import add_account

HX = {"HX-Request": "true"}


def accounts(app: FastAPI) -> dict[str, str]:
    with app.state.sessionmaker() as db:
        return {a.email: a.status for a in db.scalars(select(GmailAccount))}


def toast(response) -> dict[str, str]:  # type: ignore[no-untyped-def]
    return json.loads(response.headers["HX-Trigger"])["sc:toast"]


def test_change_the_status_of_the_selected_accounts(app: FastAPI, client: TestClient) -> None:
    ids = [add_account(app, f"u{i}@gmail.com") for i in range(4)]

    response = client.post(
        "/gmail/bulk-status", data={"ids": ids[:3], "new_status": "disabled"}, headers=HX
    )

    assert response.status_code == 200
    assert accounts(app) == {
        "u0@gmail.com": "disabled",
        "u1@gmail.com": "disabled",
        "u2@gmail.com": "disabled",
        "u3@gmail.com": "new",
    }
    assert toast(response)["message"] == "Đã đổi 3 tài khoản sang Bị khóa."
    assert json.loads(response.headers["HX-Trigger"])["gmailChanged"] is True
    assert response.headers["HX-Reswap"] == "none"


def test_status_change_needs_a_selection_and_a_valid_status(
    app: FastAPI, client: TestClient
) -> None:
    account_id = add_account(app)

    nothing = client.post("/gmail/bulk-status", data={"new_status": "active"}, headers=HX)
    unknown = client.post(
        "/gmail/bulk-status", data={"ids": [account_id], "new_status": "lạ"}, headers=HX
    )
    missing = client.post("/gmail/bulk-status", data={"ids": [account_id]}, headers=HX)

    assert nothing.status_code == 422 and toast(nothing)["message"] == "Chưa chọn tài khoản nào."
    assert unknown.status_code == 422 and "Trạng thái không hợp lệ" in toast(unknown)["message"]
    assert missing.status_code == 422
    assert accounts(app) == {"ban.hang@gmail.com": "new"}


def test_delete_the_selected_accounts_but_keep_the_ones_given_to_profiles(
    app: FastAPI, client: TestClient, in_use: set[int]
) -> None:
    ids = [add_account(app, f"u{i}@gmail.com") for i in range(4)]
    in_use.add(ids[0])

    response = client.post("/gmail/bulk-delete", data={"ids": ids[:3]}, headers=HX)

    assert response.status_code == 200
    assert set(accounts(app)) == {"u0@gmail.com", "u3@gmail.com"}
    message = toast(response)["message"]
    assert (
        "Đã xóa 2 tài khoản." in message and "Giữ lại 1 tài khoản đang gán cho profile" in message
    )


def test_delete_everything_selected_when_nothing_is_in_use(
    app: FastAPI, client: TestClient
) -> None:
    ids = [add_account(app, f"u{i}@gmail.com") for i in range(2)]

    response = client.post("/gmail/bulk-delete", data={"ids": ids}, headers=HX)

    assert toast(response)["message"] == "Đã xóa 2 tài khoản."
    assert accounts(app) == {}


def test_bulk_delete_needs_a_selection(app: FastAPI, client: TestClient) -> None:
    add_account(app)

    response = client.post("/gmail/bulk-delete", headers=HX)

    assert response.status_code == 422 and toast(response)["tone"] == "error"
    assert len(accounts(app)) == 1


def test_only_gmail_manage_may_use_the_bulk_actions(app: FastAPI, client_with) -> None:  # type: ignore[no-untyped-def]
    account_id = add_account(app)
    for client in (client_with("gmail.view"), client_with("gmail.view", "gmail.reveal")):
        status = client.post(
            "/gmail/bulk-status", data={"ids": [account_id], "new_status": "active"}, headers=HX
        )
        assert status.status_code == 403
        assert (
            client.post("/gmail/bulk-delete", data={"ids": [account_id]}, headers=HX).status_code
            == 403
        )

    assert accounts(app) == {"ban.hang@gmail.com": "new"}


def test_the_page_has_the_selection_bar_only_for_people_who_can_manage(
    app: FastAPI,
    client: TestClient,
    client_with,  # type: ignore[no-untyped-def]
) -> None:
    add_account(app)

    manager = client.get("/gmail").text
    viewer = client_with("gmail.view").get("/gmail").text

    assert 'id="gmail-bulk"' in manager and 'data-select-all="gmail-bulk"' in manager
    assert 'name="ids"' in manager and 'form="gmail-bulk"' in manager
    assert 'hx-post="/gmail/bulk-status"' in manager and 'hx-post="/gmail/bulk-delete"' in manager
    assert re.findall(r'name="new_status"', manager)
    assert "gmail-bulk" not in viewer and 'name="ids"' not in viewer
