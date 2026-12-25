import pytest

from app.modules.proxies.parsing import (
    MAX_LINES,
    ParsedProxy,
    ProxyLineError,
    parse_line,
    parse_many,
)


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("1.2.3.4:8080", ParsedProxy("http", "1.2.3.4", 8080)),
        ("  proxy.example.com:3128  ", ParsedProxy("http", "proxy.example.com", 3128)),
        ("1.2.3.4:8080:user:pass", ParsedProxy("http", "1.2.3.4", 8080, "user", "pass")),
        ("1.2.3.4:8080:user:pa:ss", ParsedProxy("http", "1.2.3.4", 8080, "user", "pa:ss")),
        ("user:pa:ss@1.2.3.4:8080", ParsedProxy("http", "1.2.3.4", 8080, "user", "pa:ss")),
        ("socks5://1.2.3.4:1080", ParsedProxy("socks5", "1.2.3.4", 1080)),
        ("SOCKS5://u:p@h.example.com:1080", ParsedProxy("socks5", "h.example.com", 1080, "u", "p")),
        ("https://u%40x:p%3Aq@1.2.3.4:443", ParsedProxy("https", "1.2.3.4", 443, "u@x", "p:q")),
    ],
)
def test_supported_formats(line: str, expected: ParsedProxy) -> None:
    assert parse_line(line) == expected


def test_default_scheme_applies_when_the_line_has_none() -> None:
    assert parse_line("1.2.3.4:1080", default_scheme="socks5").scheme == "socks5"


@pytest.mark.parametrize(
    ("line", "message"),
    [
        ("socks4://1.2.3.4:1080", "không hỗ trợ"),
        ("1.2.3.4", "Sai định dạng"),
        ("1.2.3.4:8080:user", "Sai định dạng"),
        ("1.2.3.4:0", "Cổng phải là số từ 1 đến 65535"),
        ("1.2.3.4:70000", "Cổng phải là số từ 1 đến 65535"),
        ("1.2.3.4:abc", "Cổng phải là số từ 1 đến 65535"),
        ("999.2.3.4:8080", "Host không hợp lệ"),
        ("bad_host!:8080", "Host không hợp lệ"),
        ("user@1.2.3.4:8080", "Thiếu mật khẩu"),
    ],
)
def test_bad_lines_explain_why(line: str, message: str) -> None:
    with pytest.raises(ProxyLineError, match=message):
        parse_line(line)


def test_parse_many_numbers_lines_and_skips_blanks_and_comments() -> None:
    text = "1.2.3.4:8080\n\n# ghi chú\nkhong-hop-le\nu:p@5.6.7.8:3128\n"

    result = parse_many(text, "http")

    assert [(n, p.host) for n, p in result.items] == [(1, "1.2.3.4"), (5, "5.6.7.8")]
    assert [(n, line) for n, line, _ in result.errors] == [(4, "khong-hop-le")]


def test_parse_many_refuses_more_than_the_limit() -> None:
    text = "\n".join(f"10.0.{i // 250}.{i % 250 + 1}:8080" for i in range(MAX_LINES + 1))

    with pytest.raises(ProxyLineError, match=r"5\.000"):
        parse_many(text, "http")


def test_auto_is_a_default_only_a_line_cannot_name_it() -> None:
    from app.modules.proxies.parsing import ProxyLineError, parse_line

    assert parse_line("1.2.3.4:8080", "auto").scheme == "auto"
    assert parse_line("socks5://1.2.3.4:8080", "auto").scheme == "socks5"
    import pytest

    with pytest.raises(ProxyLineError):
        parse_line("auto://1.2.3.4:8080", "http")
