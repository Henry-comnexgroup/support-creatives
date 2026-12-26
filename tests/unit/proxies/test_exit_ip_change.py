"""antidetect-audit T12: a static proxy whose exit IP moves is written to the log."""

import logging

import pytest

from app.modules.proxies.checker import CheckResult
from app.modules.proxies.models import Proxy
from app.modules.proxies.service import _apply

LOGGER = "app.modules.proxies.service"


def proxy(exit_ip: str | None) -> Proxy:
    return Proxy(id=7, scheme="socks5", host="gw.example", port=1080, exit_ip=exit_ip)


def test_a_new_exit_ip_is_logged_with_both_ips_masked(caplog: pytest.LogCaptureFixture) -> None:
    moved = proxy("203.0.113.7")
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        _apply(moved, CheckResult(ok=True, exit_ip="198.51.100.4", latency_ms=50))

    assert moved.exit_ip == "198.51.100.4"
    [record] = [r for r in caplog.records if r.name == LOGGER]
    text = record.getMessage()
    assert "Proxy 7" in text and "203.0.x.x" in text and "198.51.x.x" in text
    assert "203.0.113.7" not in text and "198.51.100.4" not in text


@pytest.mark.parametrize(
    ("before", "result"),
    [
        (None, CheckResult(ok=True, exit_ip="198.51.100.4")),  # first check
        ("198.51.100.4", CheckResult(ok=True, exit_ip="198.51.100.4")),  # same IP
        ("198.51.100.4", CheckResult(ok=False, error="timeout")),  # failed check keeps the IP
    ],
)
def test_nothing_is_logged_otherwise(
    caplog: pytest.LogCaptureFixture, before: str | None, result: CheckResult
) -> None:
    with caplog.at_level(logging.WARNING, logger=LOGGER):
        _apply(proxy(before), result)

    assert [r for r in caplog.records if r.name == LOGGER] == []
