"""D34: pasting a list of Gmail accounts gives each new one a profile and a live proxy."""

from collections import Counter
from collections.abc import Callable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.gmail_accounts.models import GmailAccount
from app.modules.profiles.models import Profile, ProfileGmailAccount
from tests.integration.profiles.conftest import FakeGenerator, add_gmail, add_proxy


@pytest.fixture(autouse=True)
def fake_generator(app: FastAPI, generator: FakeGenerator) -> None:
    app.state.fingerprint_generator = generator


def proxies_by_email(db: Session) -> dict[str, int | None]:
    db.expire_all()
    stmt = (
        select(GmailAccount.email, Profile.proxy_id)
        .join(ProfileGmailAccount, ProfileGmailAccount.gmail_account_id == GmailAccount.id)
        .join(Profile, Profile.id == ProfileGmailAccount.profile_id)
    )
    return {email: proxy_id for email, proxy_id in db.execute(stmt)}


def paste(client: TestClient, text: str, **fields: str) -> str:
    data = {"text": text, "import_shown": "1", "auto_profile_import": "1"} | fields
    response = client.post("/gmail/import", data=data)
    assert response.status_code == 200
    return response.text


def test_the_import_panel_has_the_option_switched_on(client: TestClient) -> None:
    page = client.get("/gmail/import").text
    assert 'name="auto_profile_import" value="1" checked' in page


def test_new_accounts_get_profiles_spread_over_the_live_proxies(
    client: TestClient, db: Session
) -> None:
    first = add_proxy(db, "10.0.0.1", status="ok")
    second = add_proxy(db, "10.0.0.2", status="ok")
    add_proxy(db, "10.0.0.3", status="error")
    add_gmail(db, "cu@gmail.com")
    text = "a@gmail.com|1\nb@gmail.com|2\ncu@gmail.com|3\nc@gmail.com|4\nd@gmail.com|5"

    page = paste(client, text)

    found = proxies_by_email(db)
    assert sorted(found) == ["a@gmail.com", "b@gmail.com", "c@gmail.com", "d@gmail.com"]
    assert Counter(found.values()) == {first.id: 2, second.id: 2}
    assert "Tạo 4 profile." in page


def test_twenty_accounts_over_five_proxies_two_each_and_the_rest_none(
    client: TestClient, db: Session
) -> None:
    # antidetect-audit F2: at most SC_MAX_GMAIL_PER_PROXY (2) Gmail per proxy
    ids = [add_proxy(db, f"10.0.1.{n}", status="ok").id for n in range(1, 6)]
    paste(client, "\n".join(f"user{n:02d}@gmail.com|mk" for n in range(20)))
    assert Counter(proxies_by_email(db).values()) == {**dict.fromkeys(ids, 2), None: 10}


def test_without_a_live_proxy_the_profiles_have_none(client: TestClient, db: Session) -> None:
    page = paste(client, "a@gmail.com|1\nb@gmail.com|2")
    assert proxies_by_email(db) == {"a@gmail.com": None, "b@gmail.com": None}
    assert "Tạo 2 profile; 2 profile chưa có proxy (hết proxy sống còn chỗ)." in page


def test_switched_off_no_profile_is_made(client: TestClient, db: Session) -> None:
    add_proxy(db, "10.0.0.1", status="ok")
    paste(client, "a@gmail.com|1", auto_profile_import="")
    assert proxies_by_email(db) == {}


def test_a_refused_paste_keeps_the_option_off(client: TestClient) -> None:
    response = client.post(
        "/gmail/import", data={"text": " ", "import_shown": "1", "auto_profile_import": ""}
    )
    assert response.status_code == 422
    assert 'name="auto_profile_import" value="1" checked' not in response.text
    assert 'name="auto_profile_import" value="1"' in response.text


def test_without_profiles_manage_only_accounts_are_added(
    db: Session, client_with: Callable[..., TestClient]
) -> None:
    add_proxy(db, "10.0.0.1", status="ok")
    manager = client_with("gmail.view", "gmail.manage")
    assert "auto_profile_import" not in manager.get("/gmail/import").text
    response = manager.post(
        "/gmail/import", data={"text": "a@gmail.com|1", "auto_profile_import": "1"}
    )
    assert response.status_code == 200
    assert proxies_by_email(db) == {}


def test_one_paste_makes_at_most_the_limit_of_profiles(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.modules.profiles import gmail_extension

    monkeypatch.setattr(gmail_extension, "IMPORT_PROFILE_LIMIT", 3)
    add_proxy(db, "10.0.0.1", status="ok")
    add_proxy(db, "10.0.0.2", status="ok")  # room for 3 at 2 Gmail per proxy

    page = paste(client, "\n".join(f"user{n}@gmail.com|mk" for n in range(5)))

    assert sorted(proxies_by_email(db)) == ["user0@gmail.com", "user1@gmail.com", "user2@gmail.com"]
    assert "Tạo 3 profile." in page
    assert (
        "Còn 2 Gmail chưa có profile (mỗi lần nhập tự tạo tối đa 3 profile): lọc Profile "
        "“Chưa có” rồi bấm Tạo profile đã chọn."
    ) in page


def test_the_limit_is_one_hundred() -> None:
    from app.modules.profiles import gmail_extension

    assert gmail_extension.IMPORT_PROFILE_LIMIT == 100
