"""Dòng proxy: các dạng nhà cung cấp gửi, và dạng URL app gửi (mật khẩu mã hóa %xx)."""

import pytest

from tool_muse.bridges import parse_line


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("1.2.3.4:1080", ("socks5", "1.2.3.4", 1080, "", "")),
        ("1.2.3.4:1080:u:p", ("socks5", "1.2.3.4", 1080, "u", "p")),
        ("u:p@1.2.3.4:1080", ("socks5", "1.2.3.4", 1080, "u", "p")),
        ("socks5://u:p@1.2.3.4:1080", ("socks5", "1.2.3.4", 1080, "u", "p")),
        ("http://u:p@proxy.example:8080", ("http", "proxy.example", 8080, "u", "p")),
        # app.modules.proxies.service.proxy_url mã hóa user / mật khẩu
        ("socks5://us%40er:p%3Aa%2Fs%25s@1.2.3.4:1080", ("socks5", "1.2.3.4", 1080, "us@er", "p:a/s%s")),
    ],
)
def test_parse_line(line, expected):
    px = parse_line(line)
    assert (px["scheme"], px["host"], px["port"], px["user"], px["pass"]) == expected


@pytest.mark.parametrize("line", ["", "1.2.3.4", "1.2.3.4:abc", "1.2.3.4:1080:u", "1.2.3.4:70000"])
def test_bad_lines(line):
    with pytest.raises(ValueError):
        parse_line(line)
