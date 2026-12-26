"""D35: the import panel lists which stored live proxy each new Gmail account got.

Sửa đổi 1 (2026-12-26): the panel has no proxy box any more; proxies come from the store only
(added on /proxies), handed out by the D35 rule (no Gmail on it first, then the fewest).
"""

import re
from collections.abc import Callable
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.gmail_accounts.models import GmailAccount
from app.modules.profiles.models import Profile
from app.modules.proxies import checker
from app.modules.proxies.models import Proxy
from tests.integration.profiles.conftest import (
    FakeGenerator,
    add_gmail,
    add_profile,
    add_proxy,
    link,
)

GMAIL_IMPORT = ("gmail.view", "gmail.manage")
PROFILES = ("profiles.view", "profiles.manage")
PROXIES = ("proxies.view", "proxies.manage")


@pytest.fixture(autouse=True)
def fake_generator(app: FastAPI, generator: FakeGenerator) -> None:
    app.state.fingerprint_generator = generator


def count(db: Session, model: type) -> int:
    db.expire_all()
    return db.scalar(select(func.count()).select_from(model)) or 0


def paste(client: TestClient, text: str, **fields: str):  # type: ignore[no-untyped-def]
    data = {"text": text, "import_shown": "1", "auto_profile_import": "1"}
    return client.post("/gmail/import", data=data | fields)


def assigned(page: str) -> dict[str, str]:
    """email -> proxy id ("" for none), from the result panel's table."""
    pairs = re.findall(r'data-assigned-email="([^"]+)" data-assigned-proxy="(\d*)"', page)
    return dict(pairs)


def test_the_panel_has_no_proxy_box(
    client: TestClient, client_with: Callable[..., TestClient]
) -> None:
    every_permission = client_with(*GMAIL_IMPORT, *PROFILES, *PROXIES)

    for page in (client.get("/gmail/import").text, every_permission.get("/gmail/import").text):
        assert 'name="proxy_text"' not in page
        assert "Danh sách proxy" not in page
        assert page.count("<textarea") == 1  # the Gmail box only


def test_a_pasted_proxy_from_an_old_page_is_ignored(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[Any] = []

    async def never(*args: Any, **kwargs: Any) -> None:
        calls.append(args)
        raise AssertionError("no proxy is checked")

    monkeypatch.setattr(checker, "check", never)
    monkeypatch.setattr(checker, "detect_scheme", never)

    response = paste(client, "a@gmail.com|mk-1", proxy_text="203.0.113.10:20303:user:pass")

    assert response.status_code == 200
    assert count(db, Proxy) == 0 and calls == []
    assert count(db, GmailAccount) == 1 and count(db, Profile) == 1


def test_success_criterion_2_stored_live_proxies_go_first_to_those_without_a_gmail(
    client: TestClient, db: Session
) -> None:
    a = add_proxy(db, "10.0.0.1", status="ok", country_code="US")  # one Gmail on it already
    link(db, add_profile(db, "Máy cũ", proxy_id=a.id), add_gmail(db, "cu@gmail.com"))
    b = add_proxy(db, "10.0.0.2", status="ok", country_code="DE")  # nobody on it
    c = add_proxy(db, "10.0.0.3", status="error")
    emails = [f"e2e-{n}@example.org" for n in range(1, 4)]

    response = paste(client, "\n".join(f"{e}  p#1" for e in emails))  # two spaces

    assert response.status_code == 200
    with_status = {g.email: g.status for g in db.scalars(select(GmailAccount))}
    assert all(with_status[email] == "active" for email in emails)
    got = assigned(response.text)
    assert list(got) == emails
    assert got[emails[0]] == str(b.id)  # no Gmail on it yet
    assert sorted([got[emails[1]], got[emails[2]]]) == sorted([str(a.id), str(b.id)])
    assert str(c.id) not in got.values()
    assert "10.0.0.2:8080 · DE" in response.text
    assert "(mới)" not in response.text and "data-import-proxies" not in response.text


def test_without_profiles_manage_accounts_still_come_in_without_a_table(
    db: Session, client_with: Callable[..., TestClient]
) -> None:
    add_proxy(db, "10.0.0.1", status="ok")
    manager = client_with(*GMAIL_IMPORT, *PROXIES)

    response = paste(manager, "a@gmail.com  mk-1")

    assert response.status_code == 200
    assert count(db, GmailAccount) == 1 and count(db, Profile) == 0
    assert "data-import-assigned" not in response.text


def test_with_the_profile_option_off_accounts_come_in_without_a_profile(
    client: TestClient, db: Session
) -> None:
    add_proxy(db, "10.0.0.1", status="ok")

    response = paste(client, "a@gmail.com|mk-1", auto_profile_import="")

    assert response.status_code == 200
    assert count(db, GmailAccount) == 1 and count(db, Profile) == 0
    assert "data-import-assigned" not in response.text


def test_without_a_live_proxy_each_account_says_so(client: TestClient, db: Session) -> None:
    add_proxy(db, "10.0.0.1", status="error")

    response = paste(client, "a@gmail.com|mk-1\nb@gmail.com|mk-2")

    assert assigned(response.text) == {"a@gmail.com": "", "b@gmail.com": ""}
    assert response.text.count("Chưa có proxy") >= 2
    assert "chưa có proxy (hết proxy sống còn chỗ)" in response.text


def test_the_result_never_shows_a_gmail_password(client: TestClient, db: Session) -> None:
    add_proxy(db, "10.0.0.1", status="ok")

    response = paste(client, "a@gmail.com  pw-gmail-secret-1\nb@gmail.com|pw-gmail-secret-2")

    assert response.status_code == 200
    assert "pw-gmail-secret" not in response.text
