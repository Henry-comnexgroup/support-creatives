"""D35: import_and_check, the import of /proxies: "auto" lines are checked and keep that check.

Sửa đổi 1 (2026-12-26): the Gmail import panel has no proxy box any more, so the flag that
checked every pasted line (and stored proxies again) is gone with it.
"""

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
from tests.support import proxies as servers


def run(app: FastAPI, text: str):  # type: ignore[no-untyped-def]
    return asyncio.run(import_and_check(app.state, parse_many(text, "auto")))


def stored(app: FastAPI) -> dict[int, Proxy]:
    with app.state.sessionmaker() as db:
        return {p.id: p for p in db.scalars(select(Proxy).order_by(Proxy.id))}


def test_an_auto_line_where_no_type_works_is_an_error_and_is_not_stored(
    checking: FastAPI,
) -> None:
    result = run(checking, f"127.0.0.1:{servers.closed_port()}:user1:secret-pass")

    assert stored(checking) == {}
    assert result.added == 0
    ((number, label, reason),) = result.errors
    assert number == 1 and reason
    assert "secret-pass" not in label


def test_the_same_proxy_twice_is_stored_and_checked_once(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str | None] = []

    async def fake(proxy_url: str | None, **_kwargs: Any) -> CheckResult:
        calls.append(proxy_url)
        return CheckResult(True, exit_ip="203.0.113.5", latency_ms=5)

    monkeypatch.setattr(checker, "check", fake)

    result = run(app, "10.0.0.1:8080\n10.0.0.1:8080")  # "auto": probed once, three types

    assert (result.added, result.duplicates) == (1, 1)
    assert len(calls) == 3 and all(str(url).endswith("10.0.0.1:8080") for url in calls)
    assert [p.status for p in stored(app).values()] == ["ok"]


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
    lines = [f"10.0.1.{n}:8080" for n in range(1, 8)]  # auto: three probes each, one gate
    lines += [f"http://10.0.0.{n}:8080" for n in range(1, 4)]  # named type: not checked

    result = run(app, "\n".join(lines))

    assert peak == 3
    assert result.added == 3 and len(result.errors) == 7


def test_lines_naming_their_type_are_stored_unchecked(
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
