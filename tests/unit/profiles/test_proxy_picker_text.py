"""D40 (N7): the profile form's proxy picker marks a proxy outside SC_PROXY_EXIT_COUNTRIES."""

from app.modules.profiles.routes import proxy_text
from app.modules.proxies.models import Proxy


def proxy(country: str | None) -> Proxy:
    return Proxy(
        name="P", scheme="socks5", host="203.0.113.5", port=1080, status="ok", country_code=country
    )


def test_a_proxy_outside_the_allowed_countries_is_marked() -> None:
    text = proxy_text(proxy("UA"), 0, 2, frozenset({"US"}))
    assert text.endswith("ngoài nước cho phép")


def test_an_allowed_proxy_or_no_rule_adds_nothing() -> None:
    assert "ngoài nước" not in proxy_text(proxy("US"), 0, 2, frozenset({"US"}))
    assert "ngoài nước" not in proxy_text(proxy("UA"), 0, 2, frozenset())
    assert "ngoài nước" not in proxy_text(proxy("UA"), 0, 2)
