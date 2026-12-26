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


# D40 (N1, khảo sát import_email.txt 2026-12-26, Gmail #23 và #24): công cụ video từ chối cảnh chuyển động, Muse nói bằng
# tiếng Anh hoặc tiếng Việt mà không có chữ "safety"/"an toàn" → trước D40 tool nhắc "tạo lại" đủ 3 lần (16-31 phút).
# Câu nguyên văn từ lỗi của job 48, 53, 54 (log cắt ở cuối).
EN_23_KB1 = (
    "Creating the 10-second vertical video again from your reference image. I retried the animated version again, and the tool "
    "rejected the same scene again. This draft is 10 seconds, 9:16, with the same w"
)
VI_23_KB2 = (
    "Đang tạo lại video quảng cáo 10 giây khổ dọc 9:16 từ ảnh tham chiếu của bạn. Mình đã thử lại và công cụ vẫn từ chối cảnh "
    "chuyển động này, nên đây vẫn là bản nháp 10 giây, 9:16, giữ nguyên người phụ nữ"
)
VI_24_KB2 = (
    "Đang tạo lại video quảng cáo 10 giây, khổ dọc 9:16 từ ảnh tham chiếu của bạn. Lần tạo lại này video vẫn không tạo được từ "
    "ảnh tham chiếu, nên chưa có file video để gửi bạn."
)
# Câu tiến độ thật cùng đợt (thread của #23, #25 và log muse.log): không phải từ chối.
PROGRESS_25_KB1 = (
    "Video quảng cáo 10 giây, dọc 9:16 đang được tạo từ ảnh tham chiếu của bạn, giữ nguyên người phụ nữ, chiếc áo lót ren màu be "
    "và bối cảnh phòng ngủ, với cảnh cô đ"
)
PROGRESS_24_KB1 = "Đang tạo video quảng cáo 10 giây, khổ dọc 9:16 từ ảnh của bạn — giữ nguyên người mẫu, chiếc áo lót v"


@pytest.mark.parametrize("text", [EN_23_KB1, VI_23_KB2])
def test_a_video_tool_rejection_is_a_safety_refusal(text):
    assert reply_kind(text) == "refusal"
    with pytest.raises(Refused, match=r"^Muse từ chối: bộ lọc an toàn chặn yêu cầu này"):
        _visit_once(_state(text), since_nav=100, was_busy=True)


def test_a_video_tool_rejection_in_decomposed_unicode_is_a_refusal():
    assert reply_kind(unicodedata.normalize("NFD", VI_23_KB2)) == "refusal"


def test_still_no_video_from_the_reference_is_a_refusal_not_a_nudge():
    assert reply_kind(VI_24_KB2) == "refusal"
    with pytest.raises(Refused, match=r"^Muse từ chối nội dung"):
        _visit_once(_state(VI_24_KB2), since_nav=100, was_busy=True)


@pytest.mark.parametrize(
    "text",
    [
        PROGRESS_25_KB1,
        PROGRESS_24_KB1,
        "Recreating video",
        "Creating review video",
        "Generating voiceover",
        "Video giới thiệu áo ngực chất liệu an toàn cho da, mặc cả ngày vẫn thoáng.",
        "Lần đầu video không tạo được do máy chủ bận, mình đang thử lại.",  # chưa "vẫn": lần đầu hỏng không phải từ chối
    ],
)
def test_progress_lines_are_not_refusals(text):
    assert reply_kind(text) != "refusal"


# D40 (N2): câu báo từ chối trích đúng câu đã khớp (trước đây 160 ký tự đầu: "… đang được tạo …" đọc như đang chạy), và câu trả
# lời đầy đủ cùng thread được ghi vào muse.log để kiểm lại sau (trước đây không còn ở đâu).
LONG_REFUSAL = (
    PROGRESS_25_KB1 + "ang review về độ thoải mái của áo. Mình không tạo được video cho cảnh này với ảnh tham chiếu hiện có. "
    "Nếu bạn muốn, gửi ảnh khác rồi mình làm lại."
)


def test_matched_sentence_is_the_sentence_holding_the_match():
    from tool_muse.engine.muse import REFUSAL_RE, _matched_sentence

    quote = _matched_sentence(LONG_REFUSAL, REFUSAL_RE)
    assert quote == "Mình không tạo được video cho cảnh này với ảnh tham chiếu hiện có."
    assert _matched_sentence("x" * 900, REFUSAL_RE) == "x" * 300  # không khớp: phần đầu, tối đa 300 ký tự
    long_one = "a" * 500 + " không tạo được video cho cảnh này " + "b" * 500 + "."
    assert "không tạo được video cho cảnh" in _matched_sentence(long_one, REFUSAL_RE)
    assert len(_matched_sentence(long_one, REFUSAL_RE)) <= 300


def test_a_refusal_quotes_the_refusing_sentence_not_the_start():
    with pytest.raises(Refused) as caught:
        _visit_once(_state(LONG_REFUSAL), since_nav=100, was_busy=True)
    text = str(caught.value)
    assert text.startswith("Muse từ chối nội dung: Mình không tạo được video cho cảnh này")
    assert "đang được tạo" not in text


def test_a_failed_job_logs_the_whole_reply_and_its_thread(monkeypatch):
    import tool_muse.engine.muse as muse

    lines = []
    monkeypatch.setattr(muse, "_dbg", lambda *a: lines.append(" ".join(str(x) for x in a)))
    engine = MuseEngine({}, None)
    engine._state = lambda page, marker="": _state(LONG_REFUSAL)
    job = _Job(None, "marker", set(), None, 1200, lambda *a, **k: None, "video", 80, "nudge")
    job.was_busy, job.conv = True, "https://muse.ai/thread/d40-test"
    with pytest.raises(Refused):
        engine._visit({"page": None, "nav": time.time() - 100}, job, {})
    logged = [ln for ln in lines if "trả lời đầy đủ" in ln]
    assert logged and "https://muse.ai/thread/d40-test" in logged[0] and "Nếu bạn muốn, gửi ảnh khác" in logged[0]


# D40 (N3): quá giờ chờ là một lỗi có loại riêng; dò lại "chỉ xem" không bao giờ gửi lời tạo lại.
def test_waiting_past_max_wait_raises_waited_too_long():
    from tool_muse.engine.muse import WaitedTooLong

    engine = MuseEngine({}, None)
    engine._state = lambda page, marker="": _state("", busy=True)
    engine._stop = lambda page: None
    job = _Job(None, "marker", set(), None, 1200, lambda *a, **k: None, "video", 80, "nudge")
    job.was_busy, job.started_at = True, time.time() - 1300
    with pytest.raises(WaitedTooLong) as caught:
        engine._visit({"page": None, "nav": time.time() - 100}, job, {})
    assert getattr(caught.value, "kind", None) == "waited"


def _retry_engine(state, sent):
    engine = MuseEngine({}, None)
    engine.side_chat = True
    engine._wait_page = lambda page, ms: {"hasComposer": True}
    engine._find_msg = lambda page, task: ([], state, None, "marker")
    engine._send = lambda page, txt, marker: sent.append(txt)
    return engine


class _Page:
    def goto(self, *a, **k):
        return None


def test_a_check_only_recheck_never_sends_a_retry():
    from tool_muse.engine.muse import WaitedTooLong

    sent = []
    engine = _retry_engine({"userIdx": 0, "busy": False}, sent)
    task = {"id": "j-1", "kind": "video", "prompt": "p", "duration": 10, "checkOnly": True}
    with pytest.raises(WaitedTooLong):
        engine._begin_retry(_Page(), task, "https://muse.ai/thread/x", lambda *a, **k: None, None, 1200)
    assert sent == []


def test_a_check_only_recheck_of_a_busy_thread_waits_without_nudges():
    sent = []
    engine = _retry_engine({"userIdx": 0, "busy": True}, sent)
    task = {"id": "j-1", "kind": "video", "prompt": "p", "duration": 10, "checkOnly": True}
    job = engine._begin_retry(_Page(), task, "https://muse.ai/thread/x", lambda *a, **k: None, None, 1200)
    assert job is not None and job.was_busy and job.nudges == engine.retries
    assert sent == []


def test_a_check_only_recheck_of_a_thread_that_cannot_open_does_not_start_a_new_chat():
    from tool_muse.engine.muse import WaitedTooLong

    sent = []
    engine = _retry_engine({"userIdx": -1, "busy": False}, sent)
    task = {"id": "j-1", "kind": "video", "prompt": "p", "duration": 10, "checkOnly": True}
    with pytest.raises(WaitedTooLong):
        engine._begin_retry(_Page(), task, "https://muse.ai/thread/x", lambda *a, **k: None, None, 1200)


def test_waiting_after_a_nudge_says_how_many_nudges_were_sent():
    """D40 (N8): sau lời nhắc, dòng "Chờ Muse nhận việc" ghi "đã nhắc n/3"."""
    stages = []
    engine = MuseEngine({}, None)
    engine._state = lambda page, marker="": _state("")
    job = _Job(None, "marker", set(), None, 1200, lambda p=None, s=None, m=None: stages.append(s), "video", 80, "nudge")
    job.nudges, job.nudged_at = 1, time.time()
    engine._visit({"page": None, "nav": time.time() - 100}, job, {})
    assert f"Chờ Muse nhận việc · đã nhắc 1/{engine.retries}" in stages


# D41 (N12, spike S1-S2 2026-12-26): a Muse video card has no <video> until it is opened, so it reads as a card without src.
# Muse answers a blocked motion scene with a fallback video and words like "công cụ vẫn từ chối" + "Video duration: 0:10".
# Real replies of the D40 retest (muse.log), #24 and #23:
FALLBACK_24 = (
    "Đang tạo video quảng cáo 10 giây, khổ dọc 9:16 từ ảnh của bạn — giữ nguyên người mẫu, chiếc áo lót ren be và nền trắng, với "
    "lời review bằng tiếng Việt.\nBản có người mẫu mặc áo vẫn bị công cụ video chặn nên không tạo được. Mình gửi bạn bản quảng cáo "
    "dùng được ngay thay thế: video dọc 9:16, đúng 10 giây, quay cận cảnh chiếc áo lót ren be với giọng đọc review tiếng Việt về "
    "độ thoải mái và nâng đỡ.\nVideo duration: 0:10\n0:10"
)
FALLBACK_23 = (
    "Đang tạo lại video quảng cáo 10 giây khổ dọc 9:16 từ ảnh tham chiếu của bạn.\nMình đã thử lại và công cụ vẫn từ chối cảnh "
    "chuyển động này, nên đây là bản nháp 10 giây, 9:16, giữ nguyên người phụ nữ, áo lót be và phòng ngủ trong ảnh, kèm zoom chậm, "
    "phụ đề và giọng đọc review tiếng Việt về dây bản to không hằn vai; cử động miệng và tay của người mẫu vẫn là phần còn thiếu."
    "\nVideo duration: 0:10\n0:10"
)
UNOPENED = {"src": "", "w": 0, "h": 0, "dur": 0, "name": "", "dl": False, "idx": 2}
OPENED = {"src": "blob:https://muse.ai/v", "w": 1080, "h": 1920, "dur": 10, "name": "", "dl": False, "idx": 2}


def _card_engine(states, opened, finished):
    engine = MuseEngine({}, None)
    seq = iter(states)
    current = {}

    def state(page, marker=""):
        current["st"] = next(seq, current.get("st"))
        return current["st"]

    engine._state = state
    engine._open_card = lambda page, k: opened.append(k)
    engine._close_viewer = lambda page: None
    engine._finish = lambda job, settings, cards, page=None: finished.append(cards) or {"file": "v.mp4"}
    job = _Job(None, "marker", set(), None, 1200, lambda *a, **k: None, "video", 80, "nudge")
    job.was_busy = True
    return engine, job


@pytest.mark.parametrize("reply", [FALLBACK_24, FALLBACK_23])
def test_an_unopened_card_is_opened_and_its_video_taken_not_refused(reply):
    """Bench 2026-12-26 (D41 T8): a click as soon as the card shows is ignored; 8 s later it opens the card in 2 s. So the
    card is clicked CARD_CLICK_DELAY after it showed, then taken once its <video> has a src."""
    from tool_muse.engine.muse import CARD_CLICK_DELAY

    opened, finished = [], []
    engine, job = _card_engine([_state(reply, videos=[UNOPENED]), _state(reply, videos=[UNOPENED]), _state(reply, videos=[OPENED])], opened, finished)
    tab = {"page": None, "nav": time.time() - 100}
    assert engine._visit(tab, job, {}) == "wait"
    assert opened == []  # just showed: not clicked yet
    job.card_wait_from -= CARD_CLICK_DELAY
    assert engine._visit(tab, job, {}) == "wait"
    assert opened == [0]
    assert engine._visit(tab, job, {}) == "done"
    assert finished == [[OPENED]] and job.result["file"] == "v.mp4"


def test_a_card_still_closed_after_a_click_is_clicked_again():
    from tool_muse.engine.muse import CARD_CLICK_DELAY, CARD_RECLICK_SEC

    opened, finished = [], []
    engine, job = _card_engine([_state(FALLBACK_24, videos=[UNOPENED])], opened, finished)
    tab = {"page": None, "nav": time.time() - 100}
    job.card_seen_nav, job.card_wait_from = tab["nav"], time.time() - CARD_CLICK_DELAY
    engine._visit(tab, job, {})
    assert opened == [0]
    job.card_clicked_at -= CARD_RECLICK_SEC
    engine._visit(tab, job, {})
    assert opened == [0, 0]


# D41 N15 (bench 2026-12-26, job 57 on #23): in the tab watching the job, three clicks on the card timed out, so the reply's
# words made the job a refusal although the video was there; recover-video took it from a freshly loaded page 5 minutes later.
def test_a_card_that_does_not_open_on_a_page_load_is_visited_again_not_refused():
    from tool_muse.engine.muse import CARD_OPEN_SEC

    opened, finished = [], []
    engine, job = _card_engine([_state(FALLBACK_23, videos=[UNOPENED])], opened, finished)
    tab = {"page": None, "nav": time.time() - 100}
    job.card_seen_nav, job.card_wait_from = tab["nav"], time.time() - CARD_OPEN_SEC - 1
    assert engine._visit(tab, job, {}) == "released"  # the batch loop comes back on a fresh page
    assert finished == []


def test_a_card_that_does_not_open_on_two_page_loads_goes_to_a_check_only_recheck():
    from tool_muse.engine.muse import CARD_LOADS, CARD_OPEN_SEC, WaitedTooLong

    opened, finished = [], []
    engine, job = _card_engine([_state(FALLBACK_23, videos=[UNOPENED])], opened, finished)
    for load in range(CARD_LOADS):
        tab = {"page": None, "nav": time.time() - 100 + load}  # every visit is a new page load
        assert engine._visit(tab, job, {}) == "wait"  # a new load counts from zero
        job.card_wait_from = time.time() - CARD_OPEN_SEC - 1
        if load < CARD_LOADS - 1:
            assert engine._visit(tab, job, {}) == "released"
    with pytest.raises(WaitedTooLong, match="không mở được") as caught:
        engine._visit(tab, job, {})
    assert caught.value.kind == "waited" and finished == []


class _Card:
    """Locator of a Muse video card: a plain click raises `fail` (Playwright's message with its call log), a forced one works."""

    def __init__(self, fail=None):
        self.calls, self.fail = [], fail

    def nth(self, k):
        return self

    def scroll_into_view_if_needed(self, timeout=None):
        self.calls.append("scroll")

    def click(self, timeout=None, force=False):
        self.calls.append("force" if force else "click")
        if self.fail and not force:
            raise self.fail


class _CardPage:
    def __init__(self, card):
        self.card = card

    def locator(self, selector):
        return self.card


CLICK_TIMEOUT = TimeoutError(
    "Locator.click: Timeout 8000ms exceeded.\nCall log:\n"
    '  - waiting for locator("[data-testid=\\"hatch-chat-attachment-presentation-video\\"]").nth(0)\n'
    '    - locator resolved to <div data-testid="hatch-chat-attachment-presentation-video">…</div>\n'
    "  - attempting click action\n"
    "    2 \u00d7 waiting for element to be visible, enabled and stable\n"
    "      - element is visible, enabled and stable\n"
    "      - scrolling into view if needed\n"
    "      - done scrolling\n"
    '      - <div data-testid="hatch-status-panel-sliding-surface">…</div> intercepts pointer events\n'
    "    - retrying click action\n"
    '      - <div data-testid="hatch-status-panel-sliding-surface">…</div> intercepts pointer events\n'
    "  - cookie: hatch_session=SECRET-VALUE\n"
)


def test_a_card_click_that_times_out_is_forced_and_its_reason_logged(monkeypatch):
    """Spike S5: a forced click (a real mouse click without Playwright's checks) opens the card; dispatch_event does not."""
    import tool_muse.engine.muse as muse

    logged = []
    monkeypatch.setattr(muse, "_dbg", lambda *a: logged.append(" ".join(str(x) for x in a)))
    card = _Card(CLICK_TIMEOUT)
    MuseEngine({}, None)._open_card(_CardPage(card), 0)
    assert card.calls == ["scroll", "click", "force"]
    line = muse.redact(logged[-1])
    assert "intercepts pointer events" in line and "Timeout 8000ms" in line
    assert line.count("intercepts pointer events") == 1
    assert "SECRET" not in line and "cookie" not in line.lower()


def test_a_card_click_that_works_is_not_forced():
    card = _Card()
    MuseEngine({}, None)._open_card(_CardPage(card), 0)
    assert card.calls == ["scroll", "click"]


@pytest.mark.parametrize("check_only", [True, False])
def test_a_recheck_with_a_card_that_does_not_open_never_asks_muse_again(check_only):
    """A video that is there but closed is not "Muse has not answered", and a retry message would spend a video on it."""
    from tool_muse.engine.muse import WaitedTooLong

    sent = []
    engine = _retry_engine(_state(FALLBACK_23, videos=[UNOPENED]), sent)
    task = {"id": "j-1", "kind": "video", "prompt": "p", "duration": 10, "checkOnly": check_only}
    with pytest.raises(WaitedTooLong, match="không mở được"):
        engine._begin_retry(_Page(), task, "https://muse.ai/thread/x", lambda *a, **k: None, None, 1200)
    assert sent == []


def test_video_duration_words_without_a_card_wait_then_classify():
    from tool_muse.engine.muse import CARD_SETTLE_SEC

    opened, finished = [], []
    engine, job = _card_engine([_state(FALLBACK_24)], opened, finished)
    assert engine._visit({"page": None, "nav": time.time() - 100}, job, {}) in ("wait", "released")
    job.card_wait_from = time.time() - CARD_SETTLE_SEC - 1
    with pytest.raises(Refused):
        engine._visit({"page": None, "nav": time.time() - 100}, job, {})


def test_a_recheck_opens_an_unopened_card_too(monkeypatch):
    import tool_muse.engine.muse as muse

    monkeypatch.setattr(muse, "CARD_CLICK_DELAY", 0)
    opened = []
    engine = MuseEngine({}, None)
    seq = iter([_state("", videos=[UNOPENED]), _state("", videos=[OPENED])])
    engine._state = lambda page, marker="": next(seq, _state("", videos=[OPENED]))
    engine._open_card = lambda page, k: opened.append(k)

    class Page:
        def wait_for_timeout(self, ms):
            return None

    cards, _st, pending = engine._cards_of(Page(), "Video brief:", wait_card=5)
    assert cards == [OPENED] and opened == [0] and pending is False


# D41 T2: a fallback video carries Muse's note (the refusing sentence and the one after it), never the duration line.
def test_a_fallback_video_carries_muses_note():
    opened, finished = [], []
    engine, job = _card_engine([_state(FALLBACK_24, videos=[OPENED])], opened, finished)
    assert engine._visit({"page": None, "nav": time.time() - 100}, job, {}) == "done"
    assert job.result["note"] == (
        "Bản có người mẫu mặc áo vẫn bị công cụ video chặn nên không tạo được. Mình gửi bạn bản quảng cáo dùng được ngay thay thế: "
        "video dọc 9:16, đúng 10 giây, quay cận cảnh chiếc áo lót ren be với giọng đọc review tiếng Việt về độ thoải mái và nâng đỡ."
    )


def test_a_draft_note_stops_before_the_duration_line():
    opened, finished = [], []
    engine, job = _card_engine([_state(FALLBACK_23, videos=[OPENED])], opened, finished)
    engine._visit({"page": None, "nav": time.time() - 100}, job, {})
    note = job.result["note"]
    assert note.startswith("Mình đã thử lại và công cụ vẫn từ chối cảnh chuyển động này, nên đây là bản nháp")
    assert "Video duration" not in note and len(note) <= 400


# D41 N14: the bench note of job 52 (#25) read "…khiến công cụ từ chối.Tôi có thể… 9:24 AM": the page joins paragraphs without a
# space, the UI time is a line of its own, and the first refusal came from Muse's earlier message, not the one with the video.
# Real reply of thread 865b6619 (muse.log 2026-12-26), the name Muse used changed to "Lan".
FALLBACK_25 = (
    "Video 10 giây, dọc 9:16 đang được tạo từ ảnh tham chiếu của bạn, giữ nguyên người phụ nữ, chiếc áo lót ren màu be và bối cảnh, "
    "với cảnh cô đang review về độ thoải mái và nâng đỡ của áo. Tôi sẽ gửi video ngay khi hoàn thành.\n"
    "Lần thứ hai cũng không tạo được nên tôi đang thử lại lần nữa với bản brief ngắn gọn hơn, chỉ giữ chuyển động nhẹ của người phụ "
    "nữ trong ảnh. Tôi sẽ gửi video ngay khi xong.\n"
    "Video chưa tạo được, Lan ạ. Tôi đã thử ba lần với đúng ảnh và brief của bạn, nhưng công cụ tạo video đều báo lỗi kiểm tra nội "
    "dung và không tạo ra file nào. Có vẻ phần hình ảnh người phụ nữ lớn tuổi mặc áo lót khiến công cụ từ chối.Tôi có thể làm theo "
    "hướng khác nếu bạn muốn, ví dụ video review khi cô mặc áo ngoài, hoặc video quảng cáo dạng ảnh tĩnh có chuyển động nhẹ kèm lời "
    "thoại review.\n9:24 AM\n"
    "Lan ơi, video review với ảnh người mẫu đã bị công cụ chặn, và mình vừa thử thêm một hướng nữa sáng nay: chỉnh ảnh đó thành bản "
    "mặc áo khoác ngoài cũng bị chặn luôn, vì vẫn xuất phát từ ảnh gốc.Nên mình làm cho bạn một bản quảng cáo khác vẫn đúng 10 giây, "
    "dọc 9:16, mà chạy được: chỉ quay sản phẩm thôi, áo lót ren be chụp phẳng trên nền trắng, chuyển động zoom nhẹ, kèm lời thoại "
    "review tiếng Việt của bạn. File video đã xong và kiểm tra rồi: 10 giây, 720x1280, có tiếng.Lời thoại trong video: \u201cÁo này "
    "mặc nhẹ lắm, ren mềm không ngứa, ôm vừa mà không siết. Vai rộng nên đỡ mỏi, mặc cả ngày vẫn thoải mái. Tôi rất ưng ý!\u201dĐây "
    "là bản thay thế dùng được ngay, không phải bản video người mẫu bạn nhờ lúc đầu, vì bản đó công cụ vẫn chưa cho tạo.\n"
    "Video duration: 0:100:10\n"
    "Bạn muốn mình làm gì tiếp với bản quảng cáo sản phẩm này?Dùng bản này luôn, cảm ơn bạnThêm chữ phụ đề tiếng Việt vào video "
    "giúp mìnhThử hướng khác, không dùng ảnh người mẫu nữa"
)


def _note_of(reply):
    opened, finished = [], []
    engine, job = _card_engine([_state(reply, videos=[OPENED])], opened, finished)
    assert engine._visit({"page": None, "nav": time.time() - 100}, job, {}) == "done"
    return job.result.get("note", "")


def test_a_note_comes_from_the_message_with_the_video_without_ui_words():
    import re

    note = _note_of(FALLBACK_25)
    assert note.startswith("Lan ơi, video review với ảnh người mẫu đã bị công cụ chặn")
    assert "Nên mình làm cho bạn một bản quảng cáo khác" in note
    assert "9:24" not in note and "AM" not in note
    assert not [m for m in re.finditer(r"[.!?…][^\W\d_]", note) if m.group()[-1].isupper()]  # "gốc.Nên" is "gốc. Nên"
    assert len(note) <= 400 and not note.endswith(" ")


# D41 T11 (bench 2026-12-26, job 60 on #23, thread 0d35d35c): the fallback draft came with "Công cụ tạo chuyển động vẫn từ chối…"
# and reached the chat without a note, since "tạo chuyển động" was not a tool name the pattern knew.
FALLBACK_23_MOTION = (
    "Đang tạo video quảng cáo 10 giây khổ dọc 9:16 từ ảnh tham chiếu của bạn.\nCông cụ tạo chuyển động vẫn từ chối cảnh này, nên đây "
    "là bản nháp video quảng cáo 10 giây, khổ dọc 9:16, giữ nguyên người phụ nữ, bộ đồ lót be ren và phòng ngủ trong ảnh, kèm zoom "
    "chậm, giọng đọc review tiếng Việt và phụ đề về dây bản to không hằn vai, nâng đỡ tốt, mềm thoáng; phần còn thiếu là cử động miệng "
    "và tay của người mẫu.\nVideo duration: 0:10\n0:10"
)


def test_the_motion_tool_refusing_gives_the_draft_a_note():
    assert reply_kind(FALLBACK_23_MOTION) == "refusal"
    assert _note_of(FALLBACK_23_MOTION).startswith("Công cụ tạo chuyển động vẫn từ chối cảnh này, nên đây là bản nháp")


def test_a_ui_time_after_the_refusal_is_not_its_next_sentence():
    reply = "Mình đã thử lại và công cụ vẫn từ chối cảnh này.\n9:24 AM\nVideo duration: 0:10"
    assert _note_of(reply) == "Mình đã thử lại và công cụ vẫn từ chối cảnh này."


def test_a_long_note_is_cut_at_a_word():
    from tool_muse.engine.muse import _fallback_note

    note = _fallback_note("Công cụ vẫn từ chối cảnh này. " + "Mình gửi bản thay thế " * 40 + "\nVideo duration: 0:10", limit=120)
    assert len(note) <= 120 and note.endswith("…") and not note.endswith(" …")
    assert note[:-1].split(" ")[-1] in ["Mình", "gửi", "bản", "thay", "thế"]


def test_a_plain_video_has_no_note():
    opened, finished = [], []
    engine, job = _card_engine([_state("Here is your video.\nVideo duration: 0:10", videos=[OPENED])], opened, finished)
    engine._visit({"page": None, "nav": time.time() - 100}, job, {})
    assert "note" not in job.result


def test_a_recheck_task_finds_its_message_by_the_brief_mark():
    """D41 T5: a recovery cannot rebuild the prompt (muse-history context); every video brief holds "Video brief:"."""
    assert MuseEngine({}, None)._markers({"anyBrief": True, "prompt": "x", "kind": "video"}) == ["Video brief:"]
