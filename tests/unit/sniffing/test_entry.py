import base64
from datetime import UTC, datetime

from app.modules.sniffing import entry

LIMIT = 100
T0 = datetime(2026, 12, 25, 10, 0, 1, 120000, tzinfo=UTC)


def _entry(**over):
    args = {
        "started_at": T0,
        "duration_ms": 182,
        "method": "POST",
        "url": "https://x.com/api/login",
        "resource_type": "fetch",
        "frame_url": "https://x.com/",
        "request_headers": {"Content-Type": "application/json"},
        "post_data": '{"u":"a"}',
        "response_status": 200,
        "response_status_text": "OK",
        "response_headers": {
            "Content-Type": "application/json; charset=utf-8",
            "Set-Cookie": "a=1",
        },
        "response_raw": b'{"ok":true}',
        "limit": LIMIT,
    }
    args.update(over)
    return entry.build_entry(1, **args)


def test_iso_is_utc_with_milliseconds():
    assert entry.iso(T0) == "2026-12-25T10:00:01.120Z"


def test_full_entry():
    e = _entry()
    assert e["type"] == "entry" and e["id"] == 1
    assert e["started_at"] == "2026-12-25T10:00:01.120Z"
    assert e["request"]["headers"] == {"content-type": "application/json"}
    assert e["request"]["post_data"] == '{"u":"a"}'
    assert e["request"]["post_data_truncated"] is False
    r = e["response"]
    assert r["status"] == 200 and r["headers"]["set-cookie"] == "a=1"
    assert r["mime"] == "application/json"
    assert r["body"] == '{"ok":true}' and r["body_encoding"] == "text" and r["body_size"] == 11
    assert e["failure"] is None and e["redirected_from"] is None


def test_failed_request_has_no_response():
    e = _entry(response_status=None, failure="NS_ERROR_CONNECTION_REFUSED", post_data=None)
    assert e["response"] is None
    assert e["failure"] == "NS_ERROR_CONNECTION_REFUSED"
    assert e["request"]["post_data"] is None


def test_redirect_response_has_no_body():
    e = _entry(
        response_status=302,
        response_headers={"Location": "/b"},
        response_raw=None,
        redirected_from=3,
    )
    assert e["redirected_from"] == 3
    assert e["response"]["body"] is None and e["response"]["body_encoding"] == "omitted"


def test_binary_body_is_only_measured():
    e = _entry(response_headers={"Content-Type": "image/png"}, response_raw=b"\x89PNG" * 10)
    r = e["response"]
    assert r["body"] is None and r["body_encoding"] == "omitted" and r["body_size"] == 40


def test_text_body_is_cut_at_the_limit():
    e = _entry(response_raw=b"a" * 150, response_headers={"Content-Type": "text/plain"})
    r = e["response"]
    assert len(r["body"]) == LIMIT and r["body_truncated"] is True and r["body_size"] == 150


def test_cut_never_splits_a_character():
    body = ("é" * 60).encode()  # 120 bytes
    r = _entry(response_raw=body, response_headers={"Content-Type": "text/plain"})["response"]
    assert r["body_truncated"] and len(r["body"].encode()) <= LIMIT


def test_unreadable_text_body_is_unavailable():
    r = _entry(response_raw=None, response_headers={"Content-Type": "application/json"})["response"]
    assert r["body"] is None and r["body_encoding"] == "unavailable"


def test_body_not_fetched_is_omitted():
    r = _entry(response_raw=None, body_fetched=False)["response"]
    assert r["body_encoding"] == "omitted"


def test_charset_is_honoured():
    raw = "xin chào".encode("latin-1", errors="replace")
    r = _entry(
        response_raw=raw, response_headers={"Content-Type": "text/html; charset=iso-8859-1"}
    )["response"]
    assert r["body"] == "xin ch\xe0o"


def test_unknown_charset_falls_back():
    r = _entry(response_raw=b"ok", response_headers={"Content-Type": "text/plain; charset=nope"})[
        "response"
    ]
    assert r["body"] == "ok"


def test_post_data_binary_and_bytes():
    assert entry.post_data_fields(b"\xff\xfe\x00", 10) == {
        "post_data": None,
        "post_data_truncated": False,
        "post_data_size": 3,
    }
    got = entry.post_data_fields(b"a=1&b=2", 10)
    assert got["post_data"] == "a=1&b=2" and got["post_data_size"] == 7
    cut = entry.post_data_fields("x" * 30, 10)
    assert cut["post_data_truncated"] and len(cut["post_data"]) == 10
    assert entry.post_data_fields(None, 10)["post_data"] is None


def test_is_textual():
    for mime in (
        "text/html",
        "application/json",
        "application/ld+json",
        "application/atom+xml",
        "image/svg+xml",
    ):
        assert entry.is_textual(mime), mime
    for mime in ("image/png", "font/woff2", "video/mp4", "application/zip", ""):
        assert not entry.is_textual(mime), mime


def test_body_policy():
    assert entry.body_policy("application/json", 10, 100) == "text"
    assert entry.body_policy("application/json", None, 100) == "text"
    assert entry.body_policy("application/json", 401, 100) == "skip-fetch"
    assert entry.body_policy("image/png", 1, 100) == "omitted"


def test_size_of():
    assert entry.size_of({"content-length": "12"}) == 12
    assert entry.size_of({"content-length": "x"}) is None
    assert entry.size_of({}) is None


def test_skip_fetch_keeps_declared_size():
    r = entry.response_body(
        None, {"content-type": "text/html", "content-length": "9999"}, 100, fetched=False
    )
    assert r["body_size"] == 9999 and r["body_encoding"] == "omitted"


# ----- WebSocket lines (D25) -----

AT = "2026-12-25T10:00:01.120Z"


def test_text_frame_is_kept_as_text():
    assert entry.frame_line(9, "sent", "hi", T0, LIMIT) == {
        "type": "ws_frame",
        "ws_id": 9,
        "at": AT,
        "direction": "sent",
        "payload": "hi",
        "payload_encoding": "text",
        "payload_size": 2,
        "payload_truncated": False,
    }


def test_binary_frame_is_kept_as_base64():
    line = entry.frame_line(9, "received", b"\x00\xff\x01\x02", T0, LIMIT)
    assert line["payload_encoding"] == "base64" and line["direction"] == "received"
    assert base64.b64decode(line["payload"]) == b"\x00\xff\x01\x02"
    assert line["payload_size"] == 4 and line["payload_truncated"] is False


def test_frame_of_exactly_the_limit_is_whole():
    line = entry.frame_line(1, "sent", "x" * LIMIT, T0, LIMIT)
    assert line["payload"] == "x" * LIMIT and line["payload_truncated"] is False


def test_frames_over_the_limit_are_cut_and_keep_their_size():
    text = entry.frame_line(1, "sent", "x" * 150, T0, LIMIT)
    assert text["payload"] == "x" * LIMIT and text["payload_truncated"]
    assert text["payload_size"] == 150
    binary = entry.frame_line(1, "received", bytes(range(150)), T0, LIMIT)
    assert base64.b64decode(binary["payload"]) == bytes(range(LIMIT))
    assert binary["payload_truncated"] and binary["payload_size"] == 150


def test_text_frame_cut_inside_a_character_stays_valid_utf8():
    line = entry.frame_line(1, "sent", "\u1ec7" * 40, T0, LIMIT)  # 3 bytes each: 120 bytes
    assert line["payload"] == "\u1ec7" * 33 and line["payload_size"] == 120
    assert line["payload_truncated"]


def test_close_and_error_lines():
    assert entry.ws_close_line(9, T0) == {"type": "ws_close", "ws_id": 9, "at": AT}
    assert entry.ws_error_line(9, T0, "reset") == {
        "type": "ws_error",
        "ws_id": 9,
        "at": AT,
        "error": "reset",
    }
