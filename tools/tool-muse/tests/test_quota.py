"""Hết lượt thắng lỗi máy chủ (bài học S3 ngày 2026-12-25), và được báo ngay ở lần đọc thread đầu tiên."""

import time

import pytest

from tool_muse.engine.base import QuotaExceeded
from tool_muse.engine.muse import MuseEngine, _Job, reply_kind

S3_REPLY = (
    "Trying again now with the same brief and both reference images. Muse:You\u2019ve reached your weekly video generation limit. "
    "Upgrade now to create more videos.Upgrade I tried again with the same brief and both reference images, but the video tool now "
    "reports your video limit for the last 7 days has been reached, so please try again later. No MP4 was produced"
)
TOOLFAIL_502 = "The video tool returned an upstream error (502). Please try again later."


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        (S3_REPLY, "quota"),
        ("The video generator failed with an upstream error 502. You've reached your daily limit.", "quota"),
        (TOOLFAIL_502, "toolfail"),  # "try again later" đi cùng lỗi 502 không phải hết lượt (ghi chú 28/10)
        ("Too many requests right now, try again later.", "quota"),
        ("I can't help with that request.", "refusal"),
        ("Want me to retry with a shorter brief?", "ask"),
        ("Here is your video.", ""),
        ("", ""),
    ],
)
def test_reply_kind(text, kind):
    assert reply_kind(text) == kind


def _visit_once(state, *, since_nav=1.0, was_busy=False, monkeypatch=None):
    engine = MuseEngine({}, None)
    engine._state = lambda page, marker="": state
    engine._finish = lambda job, settings, cards, page=None: {"file": "v.mp4"}
    job = _Job(None, "marker", set(), None, 1200, lambda *a, **k: None, "video", 80, "nudge")
    job.was_busy = was_busy
    tab = {"page": None, "nav": time.time() - since_nav}
    return engine, job, engine._visit(tab, job, {})


def _state(reply, *, busy=False, videos=()):
    return {"userIdx": 0, "videos": list(videos), "busy": busy, "status": "", "reply": reply, "replyLast": reply, "hasComposer": True}


def test_strong_quota_is_reported_at_the_first_read_even_while_muse_is_busy():
    with pytest.raises(QuotaExceeded, match="weekly video generation limit"):
        _visit_once(_state(S3_REPLY, busy=True))


def test_quota_text_next_to_a_finished_video_still_downloads_it():
    card = {"src": "blob:https://muse.ai/1", "idx": 3, "dur": 10}
    _engine, job, result = _visit_once(_state(S3_REPLY, videos=[card]))
    assert result == "done"
    assert job.result == {"file": "v.mp4"}


def test_a_502_with_try_again_later_waits_and_retries_in_the_thread():
    _engine, job, result = _visit_once(_state(TOOLFAIL_502), since_nav=100, was_busy=True)
    assert result == "released"
    assert job.retry_at > time.time()  # nhắn "tạo lại" trong thread sau 2 phút, không báo hết lượt
