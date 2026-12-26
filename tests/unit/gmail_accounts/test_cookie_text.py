import json

import pytest

from app.modules.gmail_accounts import cookie_text
from app.modules.gmail_accounts.cookie_text import CookieTextError, parse

NOW = 1_800_000_000.0
YEAR = 365 * 24 * 3600


def test_a_header_string_without_hatch_cookies_goes_to_facebook() -> None:
    cookies = parse("c_user=100012345; xs=12%3Aabc", now=NOW)

    assert [(c["name"], c["value"], c["domain"]) for c in cookies] == [
        ("c_user", "100012345", ".facebook.com"),
        ("xs", "12%3Aabc", ".facebook.com"),
    ]
    first = cookies[0]
    assert first["path"] == "/" and first["secure"] is True and first["sameSite"] == "None"
    assert first["httpOnly"] is False and first["expires"] == NOW + YEAR


def test_a_header_string_with_a_hatch_cookie_came_from_muse_ai_whole() -> None:
    """The user's choice (2026-12-26): one hatch_* cookie makes the whole string muse.ai's, as in
    the sellers' `hatch_sess=…; datr=…; dpr=…; wd=…` exports."""
    cookies = parse("datr=d1; hatch_sess=s1; dpr=2; ps_l=1; wd=1280x720", now=NOW)

    assert {c["domain"] for c in cookies} == {".muse.ai"}
    assert [c["name"] for c in cookies] == ["datr", "hatch_sess", "dpr", "ps_l", "wd"]


def test_a_host_prefixed_cookie_is_bound_to_muse_ai_by_url() -> None:
    (cookie,) = parse("__Host-hatch_checkpoint_resume=r1", now=NOW)

    assert cookie["url"] == "https://muse.ai/" and "domain" not in cookie and "path" not in cookie
    assert cookie["secure"] is True and cookie["name"] == "__Host-hatch_checkpoint_resume"


@pytest.mark.parametrize(
    "text",
    [
        "c_user=1;xs=a=b==",  # no space after ;, a value with = in it
        "  c_user=1 ;  xs=a=b== ; ",  # spaces and a trailing ;
        "Cookie: c_user=1; xs=a=b==",  # copied from a request header
    ],
)
def test_header_strings_read_the_same(text: str) -> None:
    cookies = parse(text, now=NOW)

    assert [(c["name"], c["value"]) for c in cookies] == [("c_user", "1"), ("xs", "a=b==")]


def test_playwright_json_is_kept_as_it_is() -> None:
    given = [
        {
            "name": "datr",
            "value": "d1",
            "domain": ".facebook.com",
            "path": "/",
            "expires": 1900000000,
            "httpOnly": True,
            "secure": True,
            "sameSite": "None",
        }
    ]

    assert parse(json.dumps(given), now=NOW) == given


def test_cookie_editor_json_is_turned_into_playwright_cookies() -> None:
    given = [
        {
            "name": "xs",
            "value": "x1",
            "domain": ".facebook.com",
            "hostOnly": False,
            "path": "/",
            "expirationDate": 1900000000.5,
            "httpOnly": True,
            "secure": True,
            "sameSite": "no_restriction",
            "session": False,
            "storeId": "0",
        },
        {
            "name": "wd",
            "value": "1280x720",
            "domain": "www.facebook.com",
            "hostOnly": True,
            "path": "/",
            "session": True,
            "secure": False,
            "sameSite": "lax",
        },
        {"name": "ps_l", "value": "1", "domain": ".facebook.com", "sameSite": "unspecified"},
    ]

    xs, wd, ps_l = parse(json.dumps(given), now=NOW)

    assert xs == {
        "name": "xs",
        "value": "x1",
        "domain": ".facebook.com",
        "path": "/",
        "expires": 1900000000.5,
        "httpOnly": True,
        "secure": True,
        "sameSite": "None",
    }
    assert wd["domain"] == "www.facebook.com" and wd["sameSite"] == "Lax" and wd["expires"] == -1
    assert ps_l["sameSite"] == "Lax" and ps_l["path"] == "/" and ps_l["secure"] is False


def test_a_json_object_with_a_cookies_list_is_read_too() -> None:
    text = json.dumps(
        {
            "url": "https://www.facebook.com",
            "cookies": [{"name": "a", "value": "1", "domain": ".facebook.com"}],
        }
    )

    assert [c["name"] for c in parse(text, now=NOW)] == ["a"]


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("", "Cookie trống"),
        ("   ", "Cookie trống"),
        ("khong co dau bang", "Không đọc được cookie"),
        ("=giatri", "Không đọc được cookie"),
        ("[{]", "Không đọc được cookie"),
        ("[]", "Cookie trống"),
        ('[{"name": "a"}]', "Không đọc được cookie"),
        ('[{"name": "a", "value": "1"}]', "Không đọc được cookie"),  # JSON without a domain
        ('{"a": 1}', "Không đọc được cookie"),
        ('"chuoi"', "Không đọc được cookie"),
    ],
)
def test_unreadable_text_is_refused_without_echoing_it(text: str, reason: str) -> None:
    with pytest.raises(CookieTextError) as error:
        parse(text, now=NOW)

    assert str(error.value).startswith(reason)
    if text.strip():
        assert text.strip() not in str(error.value)


def test_limits() -> None:
    many = "; ".join(f"c{i}=v" for i in range(cookie_text.MAX_COOKIES + 1))
    with pytest.raises(CookieTextError, match="Tối đa 200 cookie"):
        parse(many, now=NOW)
    with pytest.raises(CookieTextError, match=r"Cookie tối đa 20\.000 ký tự"):
        parse("a=" + "x" * cookie_text.MAX_TEXT, now=NOW)

    assert len(parse("; ".join(f"c{i}=v" for i in range(200)), now=NOW)) == 200


def test_now_defaults_to_the_clock() -> None:
    (cookie,) = parse("c_user=1")

    assert cookie["expires"] > NOW - 10 * YEAR
