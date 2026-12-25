"""D35: the proxies pasted next to Gmail accounts are all checked before they are handed out."""

import asyncio
from collections import Counter
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.modules.proxies import checker
from app.modules.proxies.checker import CheckResult
from app.modules.proxies.models import Proxy
from app.modules.proxies.parsing import parse_many
from app.modules.proxies.service import import_and_check
from tests.integration.proxies.conftest import add_proxy
from tests.support import proxies as servers


def run(app: FastAPI, text: str):  # type: ignore[no-untyped-def]
    return asyncio.run(
        import_and_check(app.state, parse_many(text, "auto"), check_known_schemes=True)
    )


def stored(app: FastAPI) -> dict[int, Proxy]:
    with app.state.sessionmaker() as db:
        return {p.id: p for p in db.scalars(select(Proxy).order_by(Proxy.id))}


def test_new_and_stored_proxies_are_all_checked(
    checking: FastAPI, http_proxy_port: int, socks_port: int
) -> None:
    known = add_proxy(checking, "127.0.0.1", http_proxy_port)  # stored, never checked
    dead_port = servers.closed_port()
    text = "\n".join(
        [
            f"127.0.0.1:{http_proxy_port}",  # the stored one, without its type
            f"socks5://127.0.0.1:{socks_port}",
            f"http://127.0.0.1:{dead_port}",
        ]
    )

    result = run(checking, text)

    proxies = stored(checking)
    alive = next(p for p in proxies.values() if p.port == socks_port)
    dead = next(p for p in proxies.values() if p.port == dead_port)
    assert result.ids == [known, alive.id, dead.id]
    assert result.new_ids == [alive.id, dead.id]
    assert (result.added, result.duplicates) == (2, 1)
    assert (result.alive, result.dead) == (2, 1)
    assert proxies[known].status == "ok" and proxies[known].exit_ip == servers.FAKE_EXIT_IP
    assert proxies[known].scheme == "http"  # checked with the type it was stored with
    assert alive.status == "ok"
    assert dead.status == "error" and dead.last_error
    assert result.errors == []


def test_a_stored_proxy_is_found_whatever_type_it_was_stored_with(
    checking: FastAPI, socks_port: int
) -> None:
    known = add_proxy(checking, "127.0.0.1", socks_port, scheme="socks5")

    result = run(checking, f"127.0.0.1:{socks_port}")

    assert result.ids == [known] and result.new_ids == []
    assert stored(checking)[known].status == "ok"


def test_an_auto_line_where_no_type_works_is_an_error_and_is_not_stored(
    checking: FastAPI,
) -> None:
    result = run(checking, f"127.0.0.1:{servers.closed_port()}:user1:secret-pass")

    assert stored(checking) == {}
    assert result.ids == []
    ((number, label, reason),) = result.errors
    assert number == 1 and reason
    assert "secret-pass" not in label


def test_the_same_proxy_twice_is_listed_and_checked_once(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str | None] = []

    async def fake(proxy_url: str | None, **_kwargs: Any) -> CheckResult:
        calls.append(proxy_url)
        return CheckResult(True, exit_ip="203.0.113.5", latency_ms=5)

    monkeypatch.setattr(checker, "check", fake)

    result = run(app, "http://10.0.0.1:8080\nhttp://10.0.0.1:8080")

    assert len(result.ids) == 1 and result.duplicates == 1
    assert calls == ["http://10.0.0.1:8080"]


def test_no_more_proxies_are_checked_at_once_than_the_setting_allows(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    # the limit counts proxies: guessing the type of one sends its three probes together
    app.state.settings = app.state.settings.model_copy(update={"proxy_check_concurrency": 3})
    busy: Counter[str] = Counter()
    peak = 0

    async def fake(proxy_url: str | None, **_kwargs: Any) -> CheckResult:
        nonlocal peak
        host = (proxy_url or "").split("://")[-1]
        busy[host] += 1
        peak = max(peak, len(+busy))
        await asyncio.sleep(0.01)
        busy[host] -= 1
        return CheckResult(False, error="Không kết nối được tới proxy")

    monkeypatch.setattr(checker, "check", fake)
    add_proxy(app, "10.9.9.9", 8080)
    lines = [f"http://10.0.0.{n}:8080" for n in range(1, 8)]
    lines += [f"10.0.1.{n}:8080" for n in range(1, 4)]  # auto: three probes each, one gate
    lines.append("10.9.9.9:8080")

    result = run(app, "\n".join(lines))

    assert peak == 3
    assert result.added == 7 and result.dead == 8 and len(result.errors) == 3


def test_without_the_flag_lines_naming_their_type_are_not_checked(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str | None] = []

    async def fake(proxy_url: str | None, **_kwargs: Any) -> CheckResult:
        calls.append(proxy_url)
        return CheckResult(True, exit_ip="203.0.113.5", latency_ms=5)

    monkeypatch.setattr(checker, "check", fake)

    result = asyncio.run(import_and_check(app.state, parse_many("http://10.0.0.1:8080", "auto")))

    assert calls == [] and result.added == 1
    assert next(iter(stored(app).values())).status == "unchecked"
