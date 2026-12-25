"""D35: proxies pasted beside the Gmail accounts are stored, checked, then spread over them."""

import re
from collections.abc import Callable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.gmail_accounts.models import GmailAccount
from app.modules.profiles.models import Profile
from app.modules.proxies.models import Proxy
from tests.integration.profiles.conftest import (
    FakeGenerator,
    add_gmail,
    add_profile,
    add_proxy,
    link,
)
from tests.support import proxies as servers

GMAIL_IMPORT = ("gmail.view", "gmail.manage")
PROFILES = ("profiles.view", "profiles.manage")
PROXIES = ("proxies.view", "proxies.manage")


@pytest.fixture(autouse=True)
def fake_generator(app: FastAPI, generator: FakeGenerator) -> None:
    app.state.fingerprint_generator = generator


def count(db: Session, model: type) -> int:
    db.expire_all()
    return db.scalar(select(func.count()).select_from(model)) or 0


def stored_proxies(db: Session) -> list[Proxy]:
    db.expire_all()
    return list(db.scalars(select(Proxy).order_by(Proxy.id)))


def paste(client: TestClient, text: str, proxies: str, **fields: str):  # type: ignore[no-untyped-def]
    data = {"text": text, "proxy_text": proxies, "import_shown": "1", "auto_profile_import": "1"}
    return client.post("/gmail/import", data=data | fields)


def test_the_panel_has_the_proxy_box(client: TestClient) -> None:
    page = client.get("/gmail/import").text

    assert 'name="proxy_text"' in page and "host:port:user:pass" in page


def test_only_proxies_are_stored_and_checked(
    checking: FastAPI, client: TestClient, db: Session, http_proxy_port: int
) -> None:
    dead = servers.closed_port()
    proxies = f"127.0.0.1:{http_proxy_port}\nhttp://127.0.0.1:{dead}"

    response = paste(client, "", proxies)

    assert response.status_code == 200
    assert [(p.port, p.scheme, p.status) for p in stored_proxies(db)] == [
        (http_proxy_port, "http", "ok"),
        (dead, "http", "error"),
    ]
    assert count(db, GmailAccount) == 0
    page = response.text
    assert 'data-proxies-added="2"' in page
    assert 'data-proxies-alive="1"' in page and 'data-proxies-dead="1"' in page


def test_no_password_of_a_pasted_proxy_is_ever_shown(checking: FastAPI, client: TestClient) -> None:
    proxies = "\n".join(
        [
            "khong-hop-le:secret-aaa",  # cannot be read at all
            f"127.0.0.1:{servers.closed_port()}:user1:secret-bbb",  # no type works
            f"http://user2:secret-ccc@127.0.0.1:{servers.closed_port()}",  # dead
        ]
    )

    response = paste(client, "a@gmail.com|mk-1", proxies)

    assert response.status_code == 200
    for secret in ("secret-aaa", "secret-bbb", "secret-ccc"):
        assert secret not in response.text
    assert "Dòng 1:" in response.text and "Dòng 2:" in response.text
    assert "127.0.0.1:" in response.text  # the dead line is named by host:port


def test_without_proxies_manage_there_is_no_box_and_sending_one_is_refused(
    db: Session, client_with: Callable[..., TestClient]
) -> None:
    manager = client_with(*GMAIL_IMPORT, *PROFILES)

    assert 'name="proxy_text"' not in manager.get("/gmail/import").text
    response = paste(manager, "a@gmail.com|mk-1", "10.0.0.1:8080")

    assert response.status_code == 403
    assert count(db, Proxy) == 0 and count(db, GmailAccount) == 0


def test_without_profiles_manage_accounts_still_come_in_without_a_box(
    db: Session, client_with: Callable[..., TestClient]
) -> None:
    manager = client_with(*GMAIL_IMPORT, *PROXIES)

    assert 'name="proxy_text"' not in manager.get("/gmail/import").text
    response = paste(manager, "a@gmail.com  mk-1", "10.0.0.1:8080")

    assert response.status_code == 200
    assert count(db, GmailAccount) == 1
    assert count(db, Proxy) == 0 and count(db, Profile) == 0


def test_too_many_proxy_lines_are_refused_with_nothing_saved(
    client: TestClient, db: Session
) -> None:
    proxies = "\n".join(f"10.{i // 62500}.{i // 250 % 250}.{i % 250 + 1}:8080" for i in range(5001))

    response = paste(client, "a@gmail.com|mk-1", proxies)

    assert response.status_code == 422 and "5.000" in response.text
    assert count(db, Proxy) == 0 and count(db, GmailAccount) == 0


def test_with_the_profile_option_off_proxies_and_accounts_still_come_in(
    checking: FastAPI, client: TestClient, db: Session, http_proxy_port: int
) -> None:
    response = paste(
        client, "a@gmail.com|mk-1", f"127.0.0.1:{http_proxy_port}", auto_profile_import=""
    )

    assert response.status_code == 200
    assert count(db, Proxy) == 1 and count(db, GmailAccount) == 1
    assert count(db, Profile) == 0


# ---------- Task 8: which proxy each new account got ----------


def assigned(page: str) -> dict[str, str]:
    """email -> proxy id ("" for none), from the result panel's table."""
    pairs = re.findall(r'data-assigned-email="([^"]+)" data-assigned-proxy="(\d*)"', page)
    return dict(pairs)


def test_success_criterion_2_live_proxies_go_first_to_the_new_accounts(
    checking: FastAPI, client: TestClient, db: Session, http_proxy_port: int
) -> None:
    a = add_proxy(db, "10.0.0.1", status="ok")  # stored, alive, already one Gmail on it
    link(db, add_profile(db, "Máy cũ", proxy_id=a.id), add_gmail(db, "cu@gmail.com"))
    b = add_proxy(db, "10.0.0.2", status="error")
    dead = servers.closed_port()
    emails = [f"moi{n}@example.org" for n in range(1, 6)]

    with servers.http_proxy(("user1", "pass1")) as auth_port:
        proxies = "\n".join(
            [
                f"127.0.0.1:{auth_port}:user1:pass1",  # C
                f"127.0.0.1:{http_proxy_port}",  # D
                f"http://127.0.0.1:{dead}",  # E
            ]
        )
        response = paste(client, "\n".join(f"{e}  mk#{n}" for n, e in enumerate(emails)), proxies)

    assert response.status_code == 200
    by_port = {p.port: p for p in stored_proxies(db)}
    c, d, e = by_port[auth_port], by_port[http_proxy_port], by_port[dead]
    assert (c.status, d.status, e.status) == ("ok", "ok", "error")
    with_status = {g.email: g.status for g in db.scalars(select(GmailAccount))}
    assert all(with_status[email] == "active" for email in emails)
    got = assigned(response.text)
    assert list(got) == emails
    assert {got[emails[0]], got[emails[1]]} == {str(c.id), str(d.id)}  # nobody on them yet
    assert sorted(got[email] for email in emails[2:]) == sorted([str(a.id), str(c.id), str(d.id)])
    assert str(b.id) not in got.values() and str(e.id) not in got.values()
    assert response.text.count("(mới)") == 4  # C and D twice each


def test_the_table_shows_up_without_a_pasted_proxy_too(client: TestClient, db: Session) -> None:
    live = add_proxy(db, "10.0.0.1", status="ok", country_code="US")

    response = paste(client, "a@gmail.com|mk-1", "")

    assert assigned(response.text) == {"a@gmail.com": str(live.id)}
    assert "data-import-proxies" not in response.text  # no Proxy part: nothing was pasted there
    assert "10.0.0.1:8080 · US" in response.text


def test_without_a_live_proxy_each_account_says_so(client: TestClient, db: Session) -> None:
    add_proxy(db, "10.0.0.1", status="error")

    response = paste(client, "a@gmail.com|mk-1\nb@gmail.com|mk-2", "")

    assert assigned(response.text) == {"a@gmail.com": "", "b@gmail.com": ""}
    assert response.text.count("Chưa có proxy") >= 2
    assert "chưa có proxy (hết proxy sống)" in response.text


def test_the_result_never_shows_a_gmail_or_proxy_password(
    checking: FastAPI, client: TestClient, http_proxy_port: int
) -> None:
    with servers.http_proxy(("user1", "pw-proxy-secret")) as auth_port:
        response = paste(
            client,
            "a@gmail.com  pw-gmail-secret-1\nb@gmail.com|pw-gmail-secret-2",
            f"127.0.0.1:{auth_port}:user1:pw-proxy-secret",
        )

    assert response.status_code == 200
    for secret in ("pw-gmail-secret", "pw-proxy-secret"):
        assert secret not in response.text
