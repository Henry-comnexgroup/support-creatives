"""D34: the Profile column of /gmail and its buttons."""

import json
from collections.abc import Callable
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.profiles.models import Profile, ProfileGmailAccount
from tests.integration.profiles.conftest import (
    FakeGenerator,
    add_gmail,
    add_profile,
    add_proxy,
    link,
)


@pytest.fixture(autouse=True)
def fake_generator(app: FastAPI, generator: FakeGenerator) -> None:
    app.state.fingerprint_generator = generator


def events(response: Any) -> dict[str, Any]:
    return json.loads(response.headers["HX-Trigger"])


def toast_of(response: Any) -> dict[str, Any]:
    return events(response)["sc:toast"]


def holder(db: Session, gmail_id: int) -> Profile | None:
    db.expire_all()
    stmt = (
        select(Profile)
        .join(ProfileGmailAccount, ProfileGmailAccount.profile_id == Profile.id)
        .where(ProfileGmailAccount.gmail_account_id == gmail_id)
    )
    return db.scalar(stmt)


# ---------- the column ----------


def test_the_column_shows_the_profile_and_its_proxy(client: TestClient, db: Session) -> None:
    proxy = add_proxy(db, "10.0.0.1", name="Mỹ 1", status="ok", country_code="US")
    shared = add_profile(db, "Máy chung", proxy_id=proxy.id)
    own = add_profile(db, "Máy riêng")
    a, b = add_gmail(db, "a@gmail.com"), add_gmail(db, "b@gmail.com")
    c = add_gmail(db, "c@gmail.com")
    add_gmail(db, "d@gmail.com")
    link(db, shared, a)
    link(db, shared, b)
    link(db, own, c)

    page = client.get("/gmail").text

    assert '<th scope="col">Profile</th>' in page
    assert 'data-gmail-profile="a@gmail.com"' in page
    cell_a = page.split('data-gmail-profile="a@gmail.com"')[1].split("</td>")[0]
    assert "Máy chung" in cell_a
    assert "(chung 2 Gmail)" in cell_a
    assert "Mỹ 1" in cell_a
    assert "US" in cell_a
    cell_c = page.split('data-gmail-profile="c@gmail.com"')[1].split("</td>")[0]
    assert "Máy riêng" in cell_c
    assert "Chưa có proxy" in cell_c
    assert "chung" not in cell_c
    cell_d = page.split('data-gmail-profile="d@gmail.com"')[1].split("</td>")[0]
    assert "Tạo profile" in cell_d
    assert 'id="bulk-make-profiles"' in page


def test_without_profiles_view_there_is_no_column(
    db: Session, client_with: Callable[..., TestClient]
) -> None:
    add_gmail(db, "a@gmail.com")
    page = client_with("gmail.view").get("/gmail").text
    assert '<th scope="col">Profile</th>' not in page
    assert "data-gmail-profile" not in page


def test_viewers_see_the_column_but_no_buttons(
    db: Session, client_with: Callable[..., TestClient]
) -> None:
    add_gmail(db, "a@gmail.com")
    page = client_with("gmail.view", "gmail.manage", "profiles.view").get("/gmail").text
    assert 'data-gmail-profile="a@gmail.com"' in page
    assert "Tạo profile" not in page
    assert 'id="bulk-make-profiles"' not in page


# ---------- making profiles ----------


def test_make_a_profile_for_one_account(client: TestClient, db: Session) -> None:
    busy = add_proxy(db, "10.0.0.1", status="ok", country_code="US", exit_ip="203.0.113.1")
    idle = add_proxy(db, "10.0.0.2", status="ok", country_code="US", exit_ip="203.0.113.5")
    add_profile(db, "Máy khác", proxy_id=busy.id)
    account = add_gmail(db, "a@gmail.com")

    response = client.post("/profiles/from-gmail", data={"ids": [account.id]})

    assert response.status_code == 200
    assert events(response)["gmailChanged"] is True
    profile = holder(db, account.id)
    assert profile is not None
    assert profile.name == "a@gmail.com"
    assert profile.proxy_id == idle.id
    toast = toast_of(response)
    assert toast["tone"] == "success"
    assert toast["message"] == "Đã tạo profile “a@gmail.com” · proxy US 203.0.113.5."


def test_make_profiles_for_the_selected_accounts(client: TestClient, db: Session) -> None:
    add_proxy(db, "10.0.0.1", status="ok")
    a, b = add_gmail(db, "a@gmail.com"), add_gmail(db, "b@gmail.com")
    held = add_gmail(db, "c@gmail.com")
    link(db, add_profile(db, "Máy cũ"), held)

    response = client.post("/profiles/from-gmail", data={"ids": [a.id, b.id, held.id]})

    assert holder(db, a.id) is not None
    assert holder(db, b.id) is not None
    assert holder(db, held.id).name == "Máy cũ"  # type: ignore[union-attr]
    assert toast_of(response)["message"] == ("Đã tạo 2 profile. Bỏ qua 1 Gmail đã có profile.")


def test_without_a_live_proxy_the_profile_has_none(client: TestClient, db: Session) -> None:
    add_proxy(db, "10.0.0.1", status="error")
    account = add_gmail(db, "a@gmail.com")

    response = client.post("/profiles/from-gmail", data={"ids": [account.id]})

    profile = holder(db, account.id)
    assert profile is not None
    assert profile.proxy_id is None
    toast = toast_of(response)
    assert toast["tone"] == "info"
    assert "Chưa có proxy sống nên profile “a@gmail.com” chưa có proxy." in toast["message"]


def test_nothing_chosen_is_refused(client: TestClient) -> None:
    response = client.post("/profiles/from-gmail", data={})
    assert response.status_code == 422
    assert toast_of(response)["message"] == "Chưa chọn tài khoản nào."


def test_only_accounts_with_a_profile_are_skipped(client: TestClient, db: Session) -> None:
    held = add_gmail(db, "c@gmail.com")
    link(db, add_profile(db, "Máy cũ"), held)
    response = client.post("/profiles/from-gmail", data={"ids": [held.id]})
    assert toast_of(response) == {
        "message": "Gmail đã chọn đều đã có profile.",
        "tone": "info",
    }


def test_making_profiles_needs_profiles_manage(
    db: Session, client_with: Callable[..., TestClient]
) -> None:
    account = add_gmail(db, "a@gmail.com")
    other = client_with("gmail.view", "gmail.manage", "profiles.view")
    assert other.post("/profiles/from-gmail", data={"ids": [account.id]}).status_code == 403
    assert holder(db, account.id) is None


def test_making_profiles_needs_the_csrf_token(client: TestClient, db: Session) -> None:
    account = add_gmail(db, "a@gmail.com")
    del client.headers["X-CSRF-Token"]
    response = client.post("/profiles/from-gmail", data={"ids": [account.id]})
    assert response.status_code == 403
    assert holder(db, account.id) is None
