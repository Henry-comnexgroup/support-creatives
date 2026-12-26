"""D34: work on one Gmail account checks the top three proxies before picking one."""

import asyncio
import json
import time
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.profiles import autosetup
from app.modules.profiles.models import Profile
from app.modules.proxies.models import Proxy
from tests.integration.profiles.conftest import FakeGenerator, add_gmail, add_profile, add_proxy
from tests.support import proxies as servers


@pytest.fixture(scope="module")
def ip_url() -> Iterator[str]:
    with servers.ip_echo_server() as port:
        yield f"http://127.0.0.1:{port}"


@pytest.fixture(scope="module")
def live_port() -> Iterator[int]:
    with servers.http_proxy() as port:
        yield port


@pytest.fixture(autouse=True)
def checking(app: FastAPI, ip_url: str, generator: FakeGenerator) -> FastAPI:
    """Checks go to the local IP echo server, never the internet."""
    app.state.settings = app.state.settings.model_copy(
        update={"proxy_check_url": f"{ip_url}/ip", "proxy_check_timeout": 5}
    )
    app.state.fingerprint_generator = generator
    return app


def saved(db: Session, proxy_id: int) -> Proxy:
    db.expire_all()
    proxy = db.get(Proxy, proxy_id)
    assert proxy is not None
    return proxy


def pick(app: FastAPI) -> int | None:
    return asyncio.run(autosetup.pick_live(app.state))


def test_a_dead_first_choice_is_marked_and_the_next_live_one_wins(
    app: FastAPI, db: Session, live_port: int
) -> None:
    dead = add_proxy(db, "127.0.0.1", port=servers.closed_port(), status="ok", latency_ms=10)
    live = add_proxy(db, "127.0.0.1", port=live_port, status="ok", latency_ms=50)

    assert pick(app) == live.id

    assert saved(db, dead.id).status == "error"
    assert saved(db, dead.id).last_error
    assert saved(db, live.id).status == "ok"
    assert saved(db, live.id).exit_ip == servers.FAKE_EXIT_IP


def test_only_the_top_three_are_checked(app: FastAPI, db: Session) -> None:
    dead = [
        add_proxy(db, "127.0.0.1", port=servers.closed_port(), status="ok", latency_ms=n)
        for n in (10, 20, 30)
    ]
    fourth = add_proxy(db, "127.0.0.1", port=servers.closed_port(), status="ok", latency_ms=40)

    assert pick(app) is None

    assert [saved(db, p.id).status for p in dead] == ["error", "error", "error"]
    assert saved(db, fourth.id).last_checked_at is None
    assert saved(db, fourth.id).status == "ok"


def test_the_three_checks_run_at_the_same_time(app: FastAPI, db: Session) -> None:
    app.state.settings = app.state.settings.model_copy(update={"proxy_check_timeout": 1})
    with servers.black_hole() as a, servers.black_hole() as b, servers.black_hole() as c:
        for port in (a, b, c):
            add_proxy(db, "127.0.0.1", port=port, status="ok")
        started = time.perf_counter()
        assert pick(app) is None
        assert time.perf_counter() - started < 2.5


def test_no_live_proxy_means_nothing_to_check(app: FastAPI, db: Session) -> None:
    add_proxy(db, "127.0.0.1", port=servers.closed_port(), status="error")
    assert pick(app) is None


# ---------- the routes use it for one account ----------


def events(response: Any) -> dict[str, Any]:
    return json.loads(response.headers["HX-Trigger"])


def test_making_one_profile_checks_the_proxy_first(
    client: TestClient, db: Session, live_port: int
) -> None:
    add_proxy(db, "127.0.0.1", port=servers.closed_port(), status="ok", latency_ms=10)
    live = add_proxy(db, "127.0.0.1", port=live_port, status="ok", latency_ms=50)
    account = add_gmail(db, "a@gmail.com")

    response = client.post("/profiles/from-gmail", data={"ids": [account.id]})

    assert response.status_code == 200
    db.expire_all()
    profile = db.query(Profile).one()
    assert profile.proxy_id == live.id
    assert events(response)["sc:toast"]["message"] == (
        f"Đã tạo profile “a@gmail.com” · proxy {servers.FAKE_EXIT_IP}."
    )


def test_making_several_profiles_trusts_the_last_check(client: TestClient, db: Session) -> None:
    dead = add_proxy(db, "127.0.0.1", port=servers.closed_port(), status="ok")
    a, b = add_gmail(db, "a@gmail.com"), add_gmail(db, "b@gmail.com")

    client.post("/profiles/from-gmail", data={"ids": [a.id, b.id]})

    db.expire_all()
    assert {p.proxy_id for p in db.query(Profile)} == {dead.id}
    assert saved(db, dead.id).last_checked_at is None


def test_attaching_a_proxy_checks_it_first(client: TestClient, db: Session, live_port: int) -> None:
    add_proxy(db, "127.0.0.1", port=servers.closed_port(), status="ok", latency_ms=10)
    live = add_proxy(db, "127.0.0.1", port=live_port, status="ok", latency_ms=50)
    profile = add_profile(db, "Máy 1")

    response = client.post(f"/profiles/{profile.id}/auto-proxy")

    assert response.status_code == 200
    db.expire_all()
    assert db.get(Profile, profile.id).proxy_id == live.id  # type: ignore[union-attr]


def test_attaching_when_every_check_fails_is_refused(client: TestClient, db: Session) -> None:
    add_proxy(db, "127.0.0.1", port=servers.closed_port(), status="ok")
    profile = add_profile(db, "Máy 1")

    response = client.post(f"/profiles/{profile.id}/auto-proxy")

    assert response.status_code == 409
    assert "Chưa có proxy sống" in events(response)["sc:toast"]["message"]
    db.expire_all()
    assert db.get(Profile, profile.id).proxy_id is None  # type: ignore[union-attr]


def test_a_full_proxy_is_not_checked_nor_picked(app: FastAPI, db: Session, live_port: int) -> None:
    """antidetect-audit T9: a proxy already carrying SC_MAX_GMAIL_PER_PROXY Gmail is left out."""
    from tests.integration.profiles.conftest import link

    full = add_proxy(db, "127.0.0.1", port=live_port, status="ok", latency_ms=10)
    for n in range(2):
        link(db, add_profile(db, f"Đủ {n}", proxy_id=full.id), add_gmail(db, f"f{n}@gmail.com"))
    checked_before = saved(db, full.id).last_checked_at

    assert pick(app) is None
    assert saved(db, full.id).last_checked_at == checked_before
