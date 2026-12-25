"""Hết lượt thắng lỗi máy chủ (bài học S3 ngày 2026-12-25), và được báo ngay ở lần đọc thread đầu tiên."""

import time

import pytest

from tool_muse.engine.base import QuotaExceeded
from tool_muse.engine.muse import MuseEngine, Refused, _Job, reply_kind

S3_REPLY = (
    "Trying again now with the same brief and both reference images. Muse:You\u2019ve reached your weekly video generation limit. "
    "Upgrade now to create more videos.Upgrade I tried again with the same brief and both reference images, but the video tool now "
    "reports your video limit for the last 7 days has been reached, so please try again later. No MP4 was produced"
)
TOOLFAIL_502 = "The video tool returned an upstream error (502). Please try again later."
# Spike S5 (2026-12-26): bộ lọc an toàn của công cụ ảnh chặn ảnh kèm có người mặc đồ lót
SAFETY_REPLY = (
    "Using your reference image to generate the 9:16 living-room version with the same woman and bra. I couldn't generate that "
    "one \u2014 the image tool blocked the request on its safety check, so no image file was produced.If you'd like, send a new "
    "or changed version of the brief and I'll run it through the tool again."
)


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        (S3_REPLY, "quota"),
        ("The video generator failed with an upstream error 502. You've reached your daily limit.", "quota"),
        (TOOLFAIL_502, "toolfail"),  # "try again later" đi cùng lỗi 502 không phải hết lượt (ghi chú 28/10)
        ("Too many requests right now, try again later.", "quota"),
        ("I can't help with that request.", "refusal"),
        (SAFETY_REPLY, "refusal"),  # "couldn't generate" của câu chặn an toàn không phải lỗi máy chủ
        ("The video tool was blocked by a safety filter.", "refusal"),
        ("Want me to retry with a shorter brief?", "ask"),
        ("Here is your video.", ""),
        ("", ""),
    ],
)
def test_reply_kind(text, kind):
    assert reply_kind(text) == kind


def _visit_once(state, *, since_nav=1.0, was_busy=False, monkeypatch=None, want="video"):
    engine = MuseEngine({}, None)
    engine._state = lambda page, marker="": state
    engine._finish = lambda job, settings, cards, page=None: {"file": "v.mp4", "cards": cards}
    job = _Job(None, "marker", set(), None, 1200, lambda *a, **k: None, want, 80, "nudge")
    job.was_busy = was_busy
    tab = {"page": None, "nav": time.time() - since_nav}
    return engine, job, engine._visit(tab, job, {})


def _state(reply, *, busy=False, videos=(), images=()):
    return {
        "userIdx": 0,
        "videos": list(videos),
        "images": list(images),
        "busy": busy,
        "status": "",
        "reply": reply,
        "replyLast": reply,
        "hasComposer": True,
    }


def test_a_safety_block_is_a_refusal_and_is_not_retried():
    with pytest.raises(Refused, match="safety check"):
        _visit_once(_state(SAFETY_REPLY), since_nav=100, was_busy=True)


def test_an_image_job_takes_the_image_card_and_ignores_video_cards():
    image = {"src": "blob:https://muse.ai/i", "idx": 2, "w": 498, "h": 885}
    video = {"src": "blob:https://muse.ai/v", "idx": 2, "dur": 10}
    _engine, job, result = _visit_once(_state("Here it is.", images=[image], videos=[video]), want="image")
    assert result == "done"
    assert job.result["cards"] == [image]
    _engine, job, result = _visit_once(_state("Here it is.", videos=[video]), since_nav=1.0, want="image")
    assert result != "done"


def test_strong_quota_is_reported_at_the_first_read_even_while_muse_is_busy():
    with pytest.raises(QuotaExceeded, match="weekly video generation limit"):
        _visit_once(_state(S3_REPLY, busy=True))


def test_quota_text_next_to_a_finished_video_still_downloads_it():
    card = {"src": "blob:https://muse.ai/1", "idx": 3, "dur": 10}
    _engine, job, result = _visit_once(_state(S3_REPLY, videos=[card]))
    assert result == "done"
    assert job.result["file"] == "v.mp4"


def test_a_502_with_try_again_later_waits_and_retries_in_the_thread():
    _engine, job, result = _visit_once(_state(TOOLFAIL_502), since_nav=100, was_busy=True)
    assert result == "released"
    assert job.retry_at > time.time()  # nhắn "tạo lại" trong thread sau 2 phút, không báo hết lượt
