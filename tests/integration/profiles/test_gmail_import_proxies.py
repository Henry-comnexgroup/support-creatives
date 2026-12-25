"""D35: proxies pasted beside the Gmail accounts are stored, checked, then spread over them."""

from collections.abc import Callable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.gmail_accounts.models import GmailAccount
from app.modules.profiles.models import Profile
from app.modules.proxies.models import Proxy
from tests.integration.profiles.conftest import FakeGenerator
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
