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
from app.modules.proxies import checker
from app.modules.proxies.checker import CheckResult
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


@pytest.fixture(autouse=True)
def every_check_passes(monkeypatch: pytest.MonkeyPatch) -> None:
    """Work on one account checks proxies first (test_pick_live.py); here every check passes."""

    async def passes(_proxy_url: str | None, **_kwargs: Any) -> CheckResult:
        return CheckResult(ok=True, exit_ip="203.0.113.5", country_code="US", latency_ms=5)

    monkeypatch.setattr(checker, "check", passes)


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
    a = add_gmail(db, "a@gmail.com")
    b = add_gmail(db, "b@gmail.com")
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
    link(db, add_profile(db, "Máy khác", proxy_id=busy.id), add_gmail(db, "khac@gmail.com"))  # D35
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
    a = add_gmail(db, "a@gmail.com")
    b = add_gmail(db, "b@gmail.com")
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
    assert "Chưa có proxy sống còn chỗ nên profile “a@gmail.com” chưa có proxy." in toast["message"]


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


# ---------- attaching a proxy ----------


def test_attach_a_live_proxy_to_a_profile_without_one(client: TestClient, db: Session) -> None:
    busy = add_proxy(db, "10.0.0.1", status="ok", country_code="US", exit_ip="203.0.113.1")
    idle = add_proxy(db, "10.0.0.2", status="ok", country_code="US", exit_ip="203.0.113.5")
    link(db, add_profile(db, "Máy khác", proxy_id=busy.id), add_gmail(db, "khac@gmail.com"))  # D35
    profile = add_profile(db, "a@gmail.com", notes="giữ nguyên")
    account = add_gmail(db, "a@gmail.com")
    link(db, profile, account)
    assert f'hx-post="/profiles/{profile.id}/auto-proxy"' in client.get("/gmail").text

    response = client.post(f"/profiles/{profile.id}/auto-proxy")

    assert response.status_code == 200
    assert events(response)["gmailChanged"] is True
    assert toast_of(response)["message"] == (
        "Đã gắn proxy US 203.0.113.5 cho profile “a@gmail.com”."
    )
    db.expire_all()
    changed = db.get(Profile, profile.id)
    assert changed is not None
    assert changed.proxy_id == idle.id
    assert changed.notes == "giữ nguyên"
    assert [link.gmail_account_id for link in changed.gmail_links] == [account.id]


def test_a_profile_with_a_proxy_keeps_it(client: TestClient, db: Session) -> None:
    first = add_proxy(db, "10.0.0.1", status="ok")
    add_proxy(db, "10.0.0.2", status="ok")
    profile = add_profile(db, "Máy 1", proxy_id=first.id)
    response = client.post(f"/profiles/{profile.id}/auto-proxy")
    assert response.status_code == 409
    assert toast_of(response)["message"] == "Profile này đã có proxy."
    db.expire_all()
    assert db.get(Profile, profile.id).proxy_id == first.id  # type: ignore[union-attr]


def test_attach_without_a_live_proxy_is_refused(client: TestClient, db: Session) -> None:
    add_proxy(db, "10.0.0.1", status="error")
    profile = add_profile(db, "Máy 1")
    response = client.post(f"/profiles/{profile.id}/auto-proxy")
    assert response.status_code == 409
    assert toast_of(response)["message"] == (
        "Chưa có proxy sống còn chỗ. Kiểm tra lại hoặc thêm proxy ở trang Proxy rồi thử lại."
    )
    db.expire_all()
    assert db.get(Profile, profile.id).proxy_id is None  # type: ignore[union-attr]


def test_attach_needs_profiles_manage_and_a_profile(
    client: TestClient, db: Session, client_with: Callable[..., TestClient]
) -> None:
    add_proxy(db, "10.0.0.1", status="ok")
    profile = add_profile(db, "Máy 1")
    viewer = client_with("gmail.view", "profiles.view")
    assert viewer.post(f"/profiles/{profile.id}/auto-proxy").status_code == 403
    assert client.post("/profiles/9999/auto-proxy").status_code == 404


# ---------- the filter ----------


def test_filter_accounts_with_or_without_a_profile(client: TestClient, db: Session) -> None:
    a = add_gmail(db, "a@gmail.com")
    add_gmail(db, "b@gmail.com")
    link(db, add_profile(db, "Máy 1"), a)

    def emails(url: str) -> list[str]:
        page = client.get(url).text
        return sorted(part.split('"')[0] for part in page.split('data-gmail-row="')[1:])

    assert '<select name="profile"' in client.get("/gmail").text
    assert emails("/gmail?profile=has") == ["a@gmail.com"]
    assert emails("/gmail?profile=none") == ["b@gmail.com"]
    assert emails("/gmail") == ["a@gmail.com", "b@gmail.com"]
