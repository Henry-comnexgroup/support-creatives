"""antidetect-audit T9: the block of addresses an exit IP belongs to."""

import pytest

from app.modules.proxies.service import subnet_of


@pytest.mark.parametrize(
    ("ip", "net"),
    [
        ("203.0.113.7", "203.0.113.0/24"),
        ("203.0.113.250", "203.0.113.0/24"),
        ("2001:db8:1:2:3:4:5:6", "2001:db8:1:2::/64"),
        (None, None),
        ("", None),
        ("not an ip", None),
    ],
)
def test_subnet_of(ip: str | None, net: str | None) -> None:
    assert subnet_of(ip) == net
