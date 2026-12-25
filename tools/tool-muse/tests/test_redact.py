"""Log sạch: không còn cookie, token, mật khẩu proxy hay data URL ảnh."""

from tool_muse.redact import redact

# Dạng lỗi Playwright đã thấy ngày 2026-12-25 (giá trị ở đây là giả)
PLAYWRIGHT_ERROR = """APIRequestContext.get: Received invalid Socks5 initial handshake (no accepted authentication type)
Call log:
  - → GET https://muse.ai/api/session?vm_state=live
    - user-agent: Mozilla/5.0 (X11; Linux x86_64; rv:159.0) Gecko/20100101 Firefox/159.0
    - accept: application/json
    - cookie: datr=AAAA; hatch_sess=SECRET-SESSION.v1%3Axyz; hatch_gw=v1%3ASECRET"""


def test_playwright_call_log_and_cookie_header_are_cut():
    out = redact(PLAYWRIGHT_ERROR)
    assert out.startswith("APIRequestContext.get: Received invalid Socks5 initial handshake")
    assert "SECRET" not in out
    assert "Call log" in out  # còn dấu đã cắt để người đọc biết
    assert "cookie:" not in out.lower().split("call log")[0]


def test_header_lines_without_call_log():
    out = redact("request failed\nCookie: hatch_sess=abc\nAuthorization: Bearer tok123")
    assert "abc" not in out
    assert "tok123" not in out
    assert "Cookie: [đã cắt]" in out


def test_proxy_credentials_in_urls():
    out = redact("proxy socks5://user1:p4ss@1.2.3.4:1080 died; http://u:pw@host:8080 too")
    assert "p4ss" not in out
    assert "pw@" not in out
    assert "socks5://***@1.2.3.4:1080" in out


def test_bearer_and_data_urls_and_loose_cookies():
    out = redact("token Bearer abc.def-123 image data:image/png;base64," + "A" * 200 + " hatch_sess=zzz; x=1")
    assert "abc.def-123" not in out
    assert "AAAA" not in out
    assert "data:image/png;base64,[đã cắt]" in out
    assert "zzz" not in out


def test_plain_text_is_unchanged():
    assert redact("Muse báo hết lượt tạo: weekly limit") == "Muse báo hết lượt tạo: weekly limit"
    assert redact(None) == ""
