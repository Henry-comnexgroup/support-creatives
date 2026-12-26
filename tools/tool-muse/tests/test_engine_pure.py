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
    _Job,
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


def test_compose_an_image_job_uses_the_image_template():
    engine = MuseEngine({"museTemplate": "custom video {prompt}"}, None)  # mẫu video tuỳ chỉnh không áp cho ảnh
    task = {"kind": "image", "prompt": "an older woman in a beige lace bra", "ratio": "9:16"}
    text = engine._compose(task, [], "")
    assert text.startswith("Generate 1 image, aspect ratio 9:16 (vertical portrait). Do not ask questions")
    assert text.endswith("Image brief: an older woman in a beige lace bra")
    with_refs = engine._compose({**task, "ratio": "1:1"}, [""], " Use the attached images as references (Image 1 = reference 1).")
    assert with_refs.startswith("Generate 1 image, aspect ratio 1:1 (square). Use the attached images as references")
    assert MuseEngine._brief_marker(text) == "Image brief: an older woman in a beige lace bra"


def _image_job(tmp_path, prompt="a mug"):
    job = _Job(None, "m", set(), None, 600, lambda *a, **k: None, "image", 60, "nudge")
    job.task = {"id": "j-1", "kind": "image", "prompt": prompt, "outDir": str(tmp_path)}
    return job


def test_finish_an_image_job_reads_the_full_image_and_names_it_by_type(tmp_path):
    engine = MuseEngine({}, None)
    engine._full_image = lambda page, card: ("blob:https://muse.ai/full", 1152, 2048)

    def blob_to_file(page, src, path):
        assert src == "blob:https://muse.ai/full"
        with open(path, "wb") as fh:
            fh.write(b"RIFF" + b"x" * 2000)
        return "image/webp"

    engine._blob_to_file = blob_to_file
    card = {"src": "blob:https://muse.ai/preview", "w": 498, "h": 885, "idx": 3}
    result = engine._finish(_image_job(tmp_path), {}, [card], page=object())
    assert (result["width"], result["height"], result["contentType"]) == (1152, 2048, "image/webp")
    assert result["file"].endswith(".webp") and result["file"].startswith("a-mug-")
    with open(result["path"], "rb") as fh:
        assert fh.read().startswith(b"RIFF")


class _Clicker:
    def __init__(self, fail=False, imgs=()):
        self.fail, self.imgs, self.pressed = fail, list(imgs), []
        self.keyboard = self

    def locator(self, _selector):
        return self

    @property
    def last(self):
        return self

    def click(self, timeout=None):
        if self.fail:
            raise RuntimeError("no button")

    def wait_for_timeout(self, _ms):
        pass

    def evaluate(self, _js, *_args):
        return self.imgs

    def press(self, key):
        self.pressed.append(key)


def test_full_image_takes_the_largest_image_of_the_viewer():
    engine = MuseEngine({}, None)
    page = _Clicker(imgs=[{"src": "blob:a", "w": 498, "h": 885}, {"src": "blob:b", "w": 1152, "h": 2048}])
    assert engine._full_image(page, {"src": "blob:p", "w": 498, "h": 885}) == ("blob:b", 1152, 2048)
    assert page.pressed == ["Escape"]


def test_full_image_falls_back_to_the_card_when_the_viewer_does_not_open():
    engine = MuseEngine({}, None)
    card = {"src": "blob:p", "w": 498, "h": 885}
    assert engine._full_image(_Clicker(fail=True), card) == ("blob:p", 498, 885)
    assert engine._full_image(_Clicker(imgs=[]), card) == ("blob:p", 498, 885)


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


@pytest.mark.parametrize(
    ("url", "held"),
    [
        ("https://auth.meta.com/", True),
        ("https://auth.meta.com/checkpoints/675270400317265/", True),
        ("https://AUTH.META.COM/x", True),
        ("https://muse.ai/", False),
        ("https://muse.ai/thread/new?next=https://auth.meta.com/", False),
        ("https://notauth.meta.com/", False),
        ("about:blank", False),
        ("", False),
    ],
)
def test_on_auth_reads_the_host_only(url, held):
    from tool_muse.engine.muse import on_auth

    assert on_auth(url) is held


def test_a_checkpoint_carries_its_own_kind():
    from tool_muse.engine.muse import Checkpoint

    assert Checkpoint("x").kind == "checkpoint"
