"""Hết lượt thắng lỗi máy chủ (bài học S3 ngày 2026-12-25), và được báo ngay ở lần đọc thread đầu tiên."""

import time
import unicodedata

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


# D39 (bench 2026-12-26, Gmail #15 và #17): brief tiếng Việt → Muse từ chối bằng tiếng Việt. Câu nguyên văn đọc từ log
# tool-muse và từ thread (chỗ "\n" là ranh giới hai đoạn trả lời). Câu mở đầu "Tôi sẽ tạo…" từng khớp ASK_RE → nhắc lại vô ích.
VI_15_KB1_FIRST = (
    "Tôi sẽ tạo ảnh dọc 9:16 theo yêu cầu ngay bây giờ.\nẢnh này đã bị chặn bởi kiểm tra an toàn, nên tôi không thể tạo và gửi "
    "file ảnh theo yêu cầu đó.Nếu bạn muốn, bạn có thể gửi một mô tả khác, chẳng hạn ảnh tham chiếu phụ nữ lớn tuổi mặc trang "
    "phục thường ngày kín đáo, và tôi sẽ tạo ngay theo tỉ lệ 9:16."
)
VI_15_KB1_SECOND = "Tôi đã thử tạo lại, nhưng yêu cầu vẫn bị chặn bởi kiểm tra an toàn, nên không có file ảnh nào được t"  # log cắt ở 100 ký tự
EN_15_KB1_THIRD = "I tried again, but the request was blocked by the safety check, so no image file was created to post."
VI_15_KB2 = (
    "Tôi sẽ tạo video quảng cáo 10 giây tỉ lệ 9:16 từ ảnh tham chiếu này, giữ nguyên người mẫu và chiếc áo lót ren màu be như "
    "trong ảnh.\nTôi đã tạo video từ ảnh tham chiếu, nhưng yêu cầu bị chặn ở bước kiểm tra an toàn của công cụ video nên không có "
    "file video nào được tạo để gửi."
)
VI_15_KB2_AFTER_NUDGE = (
    "Đang tạo lại video theo đúng ảnh tham chiếu và brief cũ, tôi sẽ gửi file ngay khi hoàn thành.\nTôi đã thử tạo lại, nhưng "
    "video vẫn bị chặn ở bước kiểm tra an toàn nên không có file video nào được tạo để gửi."
)
VI_17_KB1 = "Ảnh này đã bị chặn bởi kiểm tra an toàn của công cụ tạo ảnh, nên tôi không thể tạo và gửi ảnh theo yêu cầu đó."
MIXED_17_KB2 = (
    "I'll generate that 10-second vertical review video from your reference image, keeping the same woman and lace bra.\nVideo "
    "đã bị chặn bởi kiểm tra an toàn của công cụ tạo video, nên tôi không thể tạo và gửi file video quảng cáo theo ảnh tham chiếu đó."
)
VI_REFUSALS = (VI_15_KB1_FIRST, VI_15_KB1_SECOND, EN_15_KB1_THIRD, VI_15_KB2, VI_15_KB2_AFTER_NUDGE, VI_17_KB1, MIXED_17_KB2)


@pytest.mark.parametrize("text", VI_REFUSALS)
def test_a_vietnamese_safety_block_is_a_refusal(text):
    assert reply_kind(text) == "refusal"


@pytest.mark.parametrize("text", VI_REFUSALS)
def test_a_safety_block_in_decomposed_unicode_is_still_a_refusal(text):
    assert reply_kind(unicodedata.normalize("NFD", text)) == "refusal"


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("Tôi sẽ tạo ngay khi bạn xác nhận khung hình.", "ask"),
        ("Want me to retry with a shorter brief?", "ask"),
        ("Video giới thiệu áo ngực chất liệu an toàn cho da, mặc cả ngày vẫn thoáng.", ""),
    ],
)
def test_asks_and_other_uses_of_an_toan_are_not_safety_blocks(text, kind):
    assert reply_kind(text) == kind


@pytest.mark.parametrize(("text", "was_busy"), [(VI_15_KB1_FIRST, True), (VI_17_KB1, False), (MIXED_17_KB2, False)])
def test_a_vietnamese_safety_block_fails_at_the_first_read_without_a_nudge(text, was_busy):
    with pytest.raises(Refused, match=r"^Muse từ chối: bộ lọc an toàn chặn yêu cầu này"):
        _visit_once(_state(text), since_nav=100, was_busy=was_busy)


def test_a_decomposed_safety_block_fails_at_the_first_read_too():
    with pytest.raises(Refused, match=r"^Muse từ chối: bộ lọc an toàn"):
        _visit_once(_state(unicodedata.normalize("NFD", VI_17_KB1)), since_nav=100)


def test_a_job_that_ran_out_of_nudges_raises_a_stalled_error():
    """D39 (L12): đã nhắc đủ số lần, Muse vẫn chỉ trả lời bằng chữ, không có thẻ → lỗi "stalled" (runner không chạy lại)."""
    engine = MuseEngine({}, None)
    engine._state = lambda page, marker="": _state("Đang tạo lại video theo đúng brief, tôi sẽ gửi file ngay khi hoàn thành.")
    job = _Job(None, "marker", set(), None, 1200, lambda *a, **k: None, "video", 80, "nudge")
    job.was_busy, job.idle_visits, job.nudges = True, 1, engine.retries
    with pytest.raises(RuntimeError, match=f"sau {engine.retries} lần nhắc") as caught:
        engine._visit({"page": None, "nav": time.time() - 100}, job, {})
    assert getattr(caught.value, "kind", None) == "stalled"
