"""Phần logic thuần của engine Muse (không mở trình duyệt)."""

import base64
import json

import pytest

from tool_muse.engine import browser
from tool_muse.engine.muse import (
    QUOTA_RE,
    REFUSAL_RE,
    TOOLFAIL_RE,
    VIDEO_TEMPLATE,
    MuseEngine,
    framing_reply,
    parse_cookies,
)

# Câu Muse trả lời ở lần thử S3 ngày 2026-12-25 (Gmail #1 hết lượt tuần)
S3_REPLY = (
    "Trying again now with the same brief and both reference images. Muse:You\u2019ve reached your weekly video generation limit. "
    "Upgrade now to create more videos.Upgrade I tried again with the same brief and both reference images, but the video tool now "
    "reports your video limit for the last 7 days has been reached, so please try again later. No MP4 was produced"
)


def test_parse_cookies_reads_playwright_cookies_and_keeps_only_muse_domains():
    exported = [  # dạng context.cookies() của Playwright, như muse-login xuất từ Camoucat
        {
            "name": "hatch_sess",
            "value": "s",
            "domain": ".muse.ai",
            "path": "/",
            "expires": 1893456000,
            "httpOnly": True,
            "secure": True,
            "sameSite": "Lax",
        },
        {"name": "datr", "value": "d", "domain": ".facebook.com", "path": "/", "expires": -1, "httpOnly": True, "secure": True, "sameSite": "None"},
        {"name": "NID", "value": "g", "domain": ".google.com", "path": "/"},
    ]
    cookies = parse_cookies(json.dumps(exported))
    assert [c["name"] for c in cookies] == ["hatch_sess", "datr"]
    assert cookies[0] == {
        "name": "hatch_sess",
        "value": "s",
        "domain": ".muse.ai",
        "path": "/",
        "httpOnly": True,
        "secure": True,
        "expires": 1893456000.0,
        "sameSite": "Lax",
    }
    assert "expires" not in cookies[1]  # cookie phiên (-1) không mang hạn
    assert cookies[1]["sameSite"] == "None"


def test_framing_reply_quotes_back_the_framing_muse_asks_for():
    reply = (
        "Mình cần bạn xác nhận đích danh khung hình đang chờ: quay chính diện từ đầu tới dưới đai áo, bà khoảng 58 tuổi "
        "mặc áo ngực màu be. Nếu đúng, hãy nhắn lại đúng khung hình đó."
    )
    assert framing_reply(reply) == "quay chính diện từ đầu tới dưới đai áo, bà khoảng 58 tuổi mặc áo ngực màu be."


def test_framing_reply_is_empty_for_other_replies():
    assert framing_reply("Here is your video.") == ""
    assert framing_reply("") == ""


def test_reply_patterns_on_documented_sentences():
    assert QUOTA_RE.search(S3_REPLY)
    assert not TOOLFAIL_RE.search(S3_REPLY)
    assert TOOLFAIL_RE.search("The video tool returned an upstream error (502). Please try again later.")
    assert REFUSAL_RE.search("I can't help with that request.")
    assert REFUSAL_RE.search("Mình không tạo được video cho khung hình này.")


def test_compose_wraps_the_brief_and_names_images_by_number():
    engine = MuseEngine({}, None)
    task = {"prompt": "Use @Image1 as the first frame. Keep @Image2 as product reference.", "duration": 10, "ratio": "9:16"}
    text = engine._compose(task, ["@Image1", "@Image2"], " Use the attached images as references (Image 1 = Image1).")
    assert text.startswith("Generate a video: duration 10 seconds, aspect ratio 9:16 (vertical portrait).")
    assert text.endswith("Video brief: Use Image 1 as the first frame. Keep Image 2 as product reference.")
    assert "AUTONOMY (mandatory)" in VIDEO_TEMPLATE


def test_materialize_writes_a_data_url_image(tmp_path):
    png = base64.b64encode(b"\x89PNG fake").decode()
    path = browser._materialize(f"data:image/png;base64,{png}", str(tmp_path), 2)
    assert path.endswith("anh-2.png")
    with open(path, "rb") as fh:
        assert fh.read() == b"\x89PNG fake"


def test_materialize_refuses_what_is_not_an_image(tmp_path):
    with pytest.raises(RuntimeError, match="chỉ nhận JPG/PNG/WEBP"):
        browser._materialize("data:text/plain;base64,aGk=", str(tmp_path), 1)
    with pytest.raises(RuntimeError, match="Không thấy file"):
        browser._materialize(str(tmp_path / "missing.png"), str(tmp_path), 1)


def test_find_browser_falls_back_to_playwright_chromium(monkeypatch):
    monkeypatch.setattr(browser, "BROWSER_PATHS", {"chrome": [("", "/no/such/chrome")]})
    assert browser.find_browser("chrome") == ("chromium", None)


def test_data_dir_comes_from_the_environment(_data_dir):
    from tool_muse import files

    assert files.data_dir() == str(_data_dir)
    assert files.profiles_dir().startswith(str(_data_dir))
