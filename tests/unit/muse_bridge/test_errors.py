"""muse-bridge B4: the sentences the user sees, and what goes on the Gmail."""

from datetime import UTC, datetime

from app.modules.muse_bridge.errors import blocked, classify, none_left
from app.modules.muse_bridge.models import MAX_ERROR

EMAIL = "a@gmail.com"
PICK = "Chọn Gmail khác rồi bấm Gửi lại."
PICK_OR_RETRY = "Chọn Gmail khác, hoặc bấm Gửi lại để đăng nhập lại."
# 01:00 UTC = 08:00 in Vietnam
JAN_1 = datetime(2027, 1, 1, 1, 0, tzinfo=UTC)
DEC_25 = datetime(2026, 12, 25, 7, 30, tzinfo=UTC)


def test_logout_says_the_cookie_expired():
    failure = classify({"errorKind": "logout", "error": "Muse đã đăng xuất"}, EMAIL)
    assert failure.kind == "logout"
    assert failure.text == "Cookie Muse của a@gmail.com đã hết hạn. " + PICK_OR_RETRY
    assert failure.block_kind is None


def test_weekly_quota_gives_the_day_in_vietnam_time():
    job = {
        "errorKind": "quota",
        "limitReason": "limit tuần",
        "limitUntil": JAN_1.timestamp(),
        "limitMsg": "weekly limit",
    }
    failure = classify(job, EMAIL)
    assert (failure.kind, failure.block_kind, failure.until) == ("quota_week", "week", JAN_1)
    assert (
        failure.text == "a@gmail.com đã hết lượt video tuần này, dùng lại từ 01/01 08:00. " + PICK
    )
    assert failure.muse_message == "weekly limit"


def test_other_quotas_give_the_time_first():
    for reason in ("Muse hẹn giờ", "limit 24 giờ", "chưa rõ loại limit, tạm 24 giờ"):
        job = {"errorKind": "quota", "limitReason": reason, "limitUntil": DEC_25.timestamp()}
        failure = classify(job, EMAIL)
        assert (failure.kind, failure.block_kind) == ("quota_time", "time")
        assert failure.text == "a@gmail.com đang hết lượt, dùng lại từ 14:30 25/12. " + PICK


def test_a_quota_without_a_date_does_not_invent_one():
    failure = classify({"errorKind": "quota", "limitReason": "limit tuần", "limitUntil": 0}, EMAIL)
    assert failure.until is None
    assert "dùng lại từ" not in failure.text


def test_other_errors_keep_tool_muses_words_cut_at_500():
    assert (
        classify({"errorKind": "refusal", "error": "Muse từ chối nội dung"}, EMAIL).text
        == "Muse từ chối nội dung"
    )
    assert classify({"errorKind": "", "error": ""}, EMAIL).text == "tool-muse báo lỗi không rõ"
    long = classify({"errorKind": "toolfail", "error": "x" * 900}, EMAIL)
    assert (long.kind, len(long.text)) == ("other", 500)


def test_blocked_by_muse_login_uses_the_same_sentences():
    assert blocked("week", EMAIL, JAN_1).text.startswith(
        "a@gmail.com đã hết lượt video tuần này, dùng lại từ 01/01 08:00"
    )
    assert blocked("time", EMAIL, DEC_25).kind == "quota_time"


def test_an_image_quota_says_image_and_does_not_block_the_gmail():
    job = {"errorKind": "quota", "limitReason": "limit 24 giờ", "limitUntil": DEC_25.timestamp()}
    failure = classify(job, EMAIL, kind="image")
    assert failure.kind == "quota_time" and failure.block_kind is None
    assert failure.text == "a@gmail.com đã hết lượt ảnh, dùng lại từ 14:30 25/12. " + PICK
    week = classify({**job, "limitReason": "limit tuần"}, EMAIL, kind="image")
    assert week.block_kind is None and "hết lượt ảnh" in week.text
    undated = classify({"errorKind": "quota", "limitUntil": 0}, EMAIL, kind="image")
    assert undated.text == "a@gmail.com đã hết lượt ảnh. " + PICK


def test_a_logout_on_an_image_job_still_expires_the_cookie():
    failure = classify({"errorKind": "logout"}, EMAIL, kind="image")
    assert failure.kind == "logout"


def test_a_safety_block_says_what_to_change():
    job = {
        "errorKind": "refusal",
        "error": "Muse từ chối: bộ lọc an toàn chặn yêu cầu này. I couldn't generate that one",
    }
    failure = classify(job, EMAIL, kind="image")
    assert failure.kind == "other" and failure.block_kind is None
    assert failure.text == (  # D39: the sentence says what Muse blocks and what to send instead
        "Muse từ chối: bộ lọc an toàn chặn yêu cầu này. "
        "Muse hay chặn ảnh kèm hoặc mô tả có người mặc đồ lót; "
        "đổi sang ảnh sản phẩm không có người, hoặc mô tả trang phục kín hơn, rồi gửi lại."
    )
    assert len(failure.text) < MAX_ERROR


def test_another_refusal_keeps_the_words_of_tool_muse():
    job = {"errorKind": "refusal", "error": "Muse từ chối nội dung: I can't help with that"}
    failure = classify(job, EMAIL)
    assert failure.kind == "other"
    assert failure.text == "Muse từ chối nội dung: I can't help with that"


def test_none_left_replaces_the_ask_to_pick_another_gmail():
    job = {"errorKind": "quota", "limitReason": "limit tuần", "limitUntil": JAN_1.timestamp()}
    failure = none_left(classify(job, EMAIL))
    assert failure.text == (
        "a@gmail.com đã hết lượt video tuần này, dùng lại từ 01/01 08:00. "
        "Không còn Gmail nào còn lượt: thêm Gmail mới, hoặc đợi tới lúc đó rồi bấm Gửi lại."
    )
    assert failure.block_kind == "week"
    undated = none_left(classify({"errorKind": "quota", "limitUntil": 0}, EMAIL))
    assert undated.text.endswith("Không còn Gmail nào còn lượt: thêm Gmail mới rồi bấm Gửi lại.")
    logout = classify({"errorKind": "logout"}, EMAIL)
    assert none_left(logout) == logout
