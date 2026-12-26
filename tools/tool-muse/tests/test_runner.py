"""Bộ chạy với engine giả: việc gắn đúng nick, lỗi phân loại, lưu và chạy tiếp sau khi khởi động lại."""

import os
import time

import pytest
from fakes import COOKIES, COOKIES_NEW, PNG, PROXY, THREAD, FakeBridges, FakeEngine

from tool_muse.runner import TOOLFAIL_ROUNDS, WEEKLY_REASON, AccountRestingError, NotFoundError, Runner, limit_until


@pytest.fixture
def make_runner(tmp_path):
    state = {"alive": True}

    def proxy_check(p):
        if not state["alive"]:
            return {"alive": False, "error": "không kết nối được"}
        return {"alive": True, "ip": "203.0.113.10", "country": "US", "ms": 120}

    def make(engine=None, bridges=None):
        return Runner(
            engine or FakeEngine(), home=str(tmp_path / "home"), spawn=lambda f, *a: f(*a), proxy_check=proxy_check, bridges=bridges or FakeBridges()
        )

    make.proxy_state = state
    return make


def _job(runner, prompt="cảnh A", account="gmail-1", **extra):
    return runner.add_job({"account_id": account, "prompt": prompt, "images": [PNG], "duration": 10, "ratio": "9:16", **extra})


def _ready(runner, aid="gmail-1", cookies=COOKIES):
    return runner.upsert_account(aid, {"name": aid + "@x.com", "cookies": cookies, "proxy": PROXY})


# ------------------------------------------------------------------ nick
def test_upsert_reports_what_changed(make_runner):
    runner = make_runner()
    assert _ready(runner)["changed"] == ["cookies", "proxy"]
    assert _ready(runner)["changed"] == []
    assert _ready(runner, cookies=COOKIES_NEW)["changed"] == ["cookies"]


def test_upsert_refuses_cookies_without_a_session(make_runner):
    runner = make_runner()
    with pytest.raises(ValueError, match="hatch_sess"):
        runner.upsert_account("gmail-1", {"cookies": [{"name": "datr", "value": "d", "domain": ".facebook.com"}], "proxy": PROXY})
    with pytest.raises(ValueError, match="Không đọc được cookie"):
        runner.upsert_account("gmail-1", {"cookies": [], "proxy": PROXY})
    with pytest.raises(ValueError, match="Thiếu proxy"):
        runner.upsert_account("gmail-1", {"cookies": COOKIES, "proxy": ""})
    with pytest.raises(ValueError, match="Mã nick"):
        runner.upsert_account("Gmail 1!", {"cookies": COOKIES, "proxy": PROXY})


def test_socks5_with_password_gets_its_own_local_bridge(make_runner):
    bridges = FakeBridges()
    runner = make_runner(bridges=bridges)
    result = _ready(runner)
    acc = runner.accounts["gmail-1"]
    assert acc["proxy"] == {"scheme": "socks5", "host": "127.0.0.1", "port": 1082}
    assert bridges.started[1082]["host"] == "1.2.3.4"
    assert result["proxyExit"]["country"] == "US"
    assert result["warn"] == ""


def test_a_dead_proxy_is_not_saved(make_runner):
    runner = make_runner()
    make_runner.proxy_state["alive"] = False
    with pytest.raises(ValueError, match="không dùng được"):
        _ready(runner)
    assert "gmail-1" not in runner.accounts


def test_accounts_survive_a_restart_without_secrets_in_the_view(make_runner):
    _ready(make_runner())
    runner = make_runner()
    view = runner.account_view("gmail-1")
    assert view["name"] == "gmail-1@x.com"
    assert "cookies" not in view
    assert "pass" not in str(view)
    with pytest.raises(NotFoundError):
        runner.account_view("gmail-9")


# ------------------------------------------------------------------ việc
def test_a_job_runs_only_on_its_own_account(make_runner):
    engine = FakeEngine()
    runner = make_runner(engine)
    _ready(runner, "gmail-1")
    _ready(runner, "gmail-2")
    jid = _job(runner, account="gmail-1")
    runner.schedule()
    assert [c[0] for c in engine.calls] == ["gmail-1"]
    view = runner.list_jobs([jid])[0]
    assert view["status"] == "done"
    assert view["account"] == "gmail-1"
    assert (view["width"], view["height"], view["duration"]) == (720, 1280, 10.0)
    assert view["thread"] == THREAD
    assert os.path.isfile(runner.video_path(jid))


def test_add_job_validates_its_input(make_runner):
    runner = make_runner()
    _ready(runner)
    cases = [
        ({"account_id": "gmail-9", "prompt": "x"}, "Chưa có nick"),
        ({"account_id": "gmail-1", "prompt": "  "}, "Câu lệnh trống"),
        ({"account_id": "gmail-1", "prompt": "x", "images": [PNG] * 10}, "Tối đa 9"),
        ({"account_id": "gmail-1", "prompt": "x", "images": ["data:image/gif;base64,R0lG"]}, "JPG/PNG/WEBP"),
        ({"account_id": "gmail-1", "prompt": "x", "duration": 3}, "4 tới 30"),
        ({"account_id": "gmail-1", "prompt": "x", "ratio": "2:1"}, "Khung"),
        ({"account_id": "gmail-1", "prompt": "x", "kind": "gif"}, "Loại chỉ nhận video, image"),
    ]
    for spec, message in cases:
        with pytest.raises(ValueError, match=message):
            runner.add_job(spec)


def test_images_become_files_and_ack_removes_job_video_and_images(make_runner):
    runner = make_runner()
    _ready(runner)
    jid = _job(runner)
    image = runner.jobs[jid]["refs"]["images"][0]
    with open(image, "rb") as fh:
        assert fh.read() == b"\x89PNG one"
    runner.schedule()
    video = runner.video_path(jid)
    runner.ack(jid)
    assert not os.path.exists(video)
    assert not os.path.exists(image)
    assert runner.list_jobs([jid]) == []


def test_an_image_job_runs_with_its_kind_and_its_file_comes_back_typed(make_runner):
    engine = FakeEngine()
    runner = make_runner(engine)
    _ready(runner)
    jid = _job(runner, kind="image", duration=3)  # thời lượng không áp dụng cho ảnh
    runner.schedule()
    assert engine.kinds == ["image"]
    view = runner.list_jobs([jid])[0]
    assert (view["status"], view["kind"], view["width"], view["height"]) == ("done", "image", 1152, 2048)
    assert view["contentType"] == "image/webp"
    path, ctype = runner.result_file(jid)
    assert (os.path.basename(path), ctype) == (jid + ".webp", "image/webp")
    with pytest.raises(NotFoundError, match="video"):
        runner.video_path(jid)
    runner.ack(jid)
    assert not os.path.exists(path)


def test_a_video_job_keeps_its_kind_and_type(make_runner):
    engine = FakeEngine()
    runner = make_runner(engine)
    _ready(runner)
    jid = _job(runner)
    runner.schedule()
    assert engine.kinds == ["video"]
    assert runner.list_jobs([jid])[0]["kind"] == "video"
    assert runner.result_file(jid)[1] == "video/mp4"


def test_a_job_saved_before_kinds_reads_as_video(make_runner):
    runner = make_runner()
    _ready(runner)
    jid = _job(runner)
    del runner.jobs[jid]["kind"]
    assert runner.list_jobs([jid])[0]["kind"] == "video"


def test_ack_refuses_a_job_that_is_still_queued(make_runner):
    runner = make_runner()
    _ready(runner)
    jid = _job(runner)
    with pytest.raises(ValueError, match="chưa xong"):
        runner.ack(jid)
    runner.cancel(jid)
    assert runner.list_jobs([jid])[0]["status"] == "cancelled"
    runner.ack(jid)


# ------------------------------------------------------------------ lỗi
def test_quota_fails_the_job_rests_the_account_and_refuses_new_jobs(make_runner):
    runner = make_runner()
    _ready(runner)
    first = _job(runner, "QUOTA")
    later = _job(runner, "cảnh B")
    runner.jobs[later]["holdUntil"] = time.time() + 3600  # chưa tới lượt ở lô đầu
    runner.schedule()

    view = runner.list_jobs([first])[0]
    assert (view["status"], view["errorKind"], view["limitReason"]) == ("failed", "quota", WEEKLY_REASON)
    assert view["limitUntil"] == pytest.approx(time.time() + 7 * 86400, abs=60)
    assert "weekly video generation limit" in view["limitMsg"]

    runner.jobs[later]["holdUntil"] = 0
    runner.schedule()  # việc đang chờ của nick đó báo cùng lỗi, không chạy
    assert runner.list_jobs([later])[0]["errorKind"] == "quota"

    with pytest.raises(AccountRestingError) as resting:
        _job(runner)
    assert resting.value.info["errorKind"] == "quota"
    assert runner.account_view("gmail-1")["limitKind"] == "quota"


def test_the_video_quota_does_not_stop_image_jobs(make_runner):
    engine = FakeEngine()
    runner = make_runner(engine)
    _ready(runner)
    _job(runner, "QUOTA")
    runner.schedule()
    with pytest.raises(AccountRestingError):
        _job(runner)
    image = _job(runner, "ảnh A", kind="image")
    runner.schedule()
    assert runner.list_jobs([image])[0]["status"] == "done"
    assert runner.account_view("gmail-1")["imageLimit"] == {}


def test_the_image_quota_rests_only_image_jobs(make_runner):
    runner = make_runner()
    _ready(runner)
    first = _job(runner, "QUOTA", kind="image")
    runner.schedule()
    view = runner.list_jobs([first])[0]
    assert (view["status"], view["errorKind"]) == ("failed", "quota")
    assert view["limitUntil"] > time.time()
    with pytest.raises(AccountRestingError) as resting:
        _job(runner, kind="image")
    assert "lượt ảnh" in resting.value.info["error"]
    assert _job(runner)  # video vẫn nhận
    account = runner.account_view("gmail-1")
    assert account["limitKind"] == ""
    assert account["imageLimit"]["limitUntil"] == pytest.approx(view["limitUntil"])


def test_logout_stops_image_jobs_too(make_runner):
    runner = make_runner()
    _ready(runner)
    _job(runner, "LOGOUT")
    runner.schedule()
    with pytest.raises(AccountRestingError):
        _job(runner, kind="image")


def test_logout_rests_the_account_until_a_new_cookie(make_runner):
    runner = make_runner()
    _ready(runner)
    jid = _job(runner, "LOGOUT")
    runner.schedule()
    assert runner.list_jobs([jid])[0]["errorKind"] == "logout"
    view = runner.account_view("gmail-1")
    assert (view["status"], view["limitKind"]) == ("die", "logout")
    with pytest.raises(AccountRestingError):
        _job(runner)
    _ready(runner, cookies=COOKIES_NEW)  # cookie mới gỡ nghỉ hết phiên
    assert _job(runner)


def test_a_checkpoint_fails_at_once_and_rests_the_account_until_a_new_cookie(make_runner):
    engine = FakeEngine()
    runner = make_runner(engine)
    _ready(runner)
    jid = _job(runner, "CHECKPOINT")
    runner.schedule()
    view = runner.list_jobs([jid])[0]
    assert (view["status"], view["errorKind"]) == ("failed", "checkpoint")  # không thử lại
    assert "auth.meta.com" in view["error"]
    assert len(engine.calls) == 1
    account = runner.account_view("gmail-1")
    assert (account["status"], account["limitKind"]) == ("die", "checkpoint")
    with pytest.raises(AccountRestingError) as resting:
        _job(runner, kind="image")  # chặn cả việc ảnh
    assert (resting.value.info["errorKind"], "xác minh" in resting.value.info["error"]) == ("checkpoint", True)
    _ready(runner, cookies=COOKIES_NEW)  # người làm tay xong, cookie mới gỡ nghỉ
    assert _job(runner)


def test_refusal_fails_without_resting_the_account(make_runner):
    runner = make_runner()
    _ready(runner)
    jid = _job(runner, "REFUSE")
    runner.schedule()
    assert runner.list_jobs([jid])[0]["errorKind"] == "refusal"
    assert _job(runner)


def test_tool_failure_retries_in_the_same_thread_then_fails(make_runner):
    engine = FakeEngine()
    runner = make_runner(engine)
    _ready(runner)
    jid = _job(runner, "TOOLFAIL")
    runner.schedule()
    job = runner.jobs[jid]
    assert job["status"] == "queued"
    assert job["holdUntil"] > time.time() + 19 * 60  # tạo lại sau 20 phút
    for _ in range(TOOLFAIL_ROUNDS + 1):
        job["holdUntil"] = 0
        runner.schedule()
    assert {c[0] for c in engine.calls} == {"gmail-1"}
    assert engine.calls[-1][2] == THREAD  # tạo lại trong thread cũ
    assert runner.list_jobs([jid])[0]["errorKind"] == "toolfail"


def test_a_job_that_ran_out_of_nudges_is_rechecked_once_later_then_fails(make_runner):
    """D39 (L12) + D41 T3: nudged as often as allowed and still words only → no rerun; one look at the thread 3 minutes
    later (check only, nothing sent: Muse once finished a video 3 minutes after tool-muse gave up), then the failure."""
    engine = FakeEngine()
    runner = make_runner(engine)
    _ready(runner)
    jid = _job(runner, "STALL")
    runner.schedule()
    job = runner.jobs[jid]
    assert job["status"] == "queued" and "Dò lại thread sau 3 phút" in job["stage"]
    assert job["holdUntil"] > time.time() + 170
    job["holdUntil"] = 0
    runner.schedule()
    view = runner.list_jobs([jid])[0]
    assert (view["status"], view["errorKind"]) == ("failed", "other")
    assert "sau 3 lần nhắc" in view["error"] and "(đã dò lại thread sau 3 phút)" in view["error"]
    assert engine.check_only == [False, True] and len(engine.calls) == 2
    assert runner.jobs[jid]["attempts"] == 1


def test_the_late_recheck_takes_a_video_muse_finished_after_the_nudges(make_runner):
    engine = FakeEngine()
    runner = make_runner(engine)
    _ready(runner)
    jid = _job(runner, "STALL LATE")
    runner.schedule()
    runner.jobs[jid]["holdUntil"] = 0
    runner.schedule()
    assert runner.list_jobs([jid])[0]["status"] == "done"
    assert engine.check_only == [False, True]


def test_another_error_is_still_retried_on_the_same_account(make_runner):
    runner = make_runner()
    _ready(runner)
    jid = _job(runner, "FLAKY")
    runner.schedule()
    job = runner.jobs[jid]
    assert (job["status"], job["accountId"]) == ("queued", "gmail-1")
    assert "thử lại (1/4)" in job["stage"]


def test_a_crashed_batch_requeues_on_the_same_account(make_runner):
    runner = make_runner()
    _ready(runner)
    jid = _job(runner, "CRASH")
    runner.schedule()
    job = runner.jobs[jid]
    assert (job["status"], job["accountId"]) == ("queued", "gmail-1")
    assert "Chrome crashed" in job["stage"]


def test_a_restart_puts_running_jobs_back_on_their_account(make_runner):
    runner = make_runner()
    _ready(runner)
    jid = _job(runner)
    runner.jobs[jid].update(status="running", conv=THREAD)
    runner.save(force=True)
    again = make_runner()
    job = again.jobs[jid]
    assert (job["status"], job["accountId"], job["conv"]) == ("queued", "gmail-1", THREAD)


def test_check_account_marks_a_dead_session(make_runner):
    engine = FakeEngine()
    runner = make_runner(engine)
    _ready(runner)
    engine.check = {"status": "die", "message": "chưa đăng nhập"}
    assert runner.check_account("gmail-1")["status"] == "die"
    assert runner.account_view("gmail-1")["limitKind"] == "logout"
    engine.check = {"status": "ready", "message": ""}
    assert runner.check_account("gmail-1")["status"] == "ready"
    assert runner.account_view("gmail-1")["limitKind"] == ""


@pytest.mark.parametrize(
    ("msg", "reason", "hours"),
    [
        ("Please try again in 3 hours.", "Muse hẹn giờ", 3),
        ("You've reached your weekly video generation limit.", WEEKLY_REASON, 168),
        ("your video limit for the last 7 days has been reached", WEEKLY_REASON, 168),
        ("daily limit reached", "limit 24 giờ", 24),
        ("limit reached", "chưa rõ loại limit, tạm 24 giờ", 24),
    ],
)
def test_limit_until(msg, reason, hours):
    until, label = limit_until(msg, 1000.0)
    assert label == reason
    assert until == pytest.approx(1000.0 + hours * 3600)


# ------------------------------------------------------------------ antidetect-audit F4: the place
def test_upsert_keeps_the_place_and_hands_it_to_the_engine(make_runner):
    runner = make_runner()
    body = {"name": "a", "cookies": COOKIES, "proxy": PROXY, "timezone": "America/Chicago", "locale": "en-US"}

    assert runner.upsert_account("gmail-1", body)["changed"] == ["cookies", "proxy", "place"]
    assert runner.upsert_account("gmail-1", body)["changed"] == []
    wrapped = runner._wrap(runner.accounts["gmail-1"])
    assert (wrapped["timezone"], wrapped["locale"]) == ("America/Chicago", "en-US")


def test_an_older_app_sends_no_place_and_nothing_changes(make_runner):
    runner = make_runner()
    _ready(runner)
    wrapped = runner._wrap(runner.accounts["gmail-1"])
    assert wrapped.get("timezone") is None and wrapped.get("locale") is None


WRONG_PLACES = [("timezone", "America Chicago"), ("timezone", "x" * 80), ("timezone", "../etc"), ("locale", "en_US;q=1"), ("locale", 5)]


@pytest.mark.parametrize(("key", "value"), WRONG_PLACES)
def test_a_wrong_place_is_refused(make_runner, key, value):
    runner = make_runner()
    with pytest.raises(ValueError):
        runner.upsert_account("gmail-1", {"cookies": COOKIES, "proxy": PROXY, key: value})


def test_a_failed_job_is_logged_with_its_thread(make_runner):
    """D40 (N2): dòng "lỗi" trong tool-muse.log mang thread của việc, để mở lại thread kiểm câu Muse đã nói."""
    runner = make_runner()
    _ready(runner)
    jid = _job(runner, "REFUSE")
    runner.schedule()
    with open(runner.path("logs", "tool-muse.log"), encoding="utf-8") as fh:
        failed = [ln for ln in fh if " lỗi refusal " in ln and jid in ln]
    assert failed and THREAD in failed[0]


def test_waiting_too_long_rechecks_the_thread_once_without_sending_then_fails(make_runner):
    """D40 (N3): quá 20 phút trong một thread đã gửi → dò lại đúng thread đó MỘT lần ở chế độ chỉ xem (không gửi "tạo lại", không
    tốn thêm lượt), không bao giờ "thử lại (n/4)"; lần sau vẫn quá giờ → thất bại."""
    engine = FakeEngine()
    runner = make_runner(engine)
    _ready(runner)
    jid = _job(runner, "WAIT")
    runner.schedule()
    job = runner.jobs[jid]
    assert job["status"] == "queued"
    assert "thử lại" not in job["stage"] and "Dò lại" in job["stage"]
    job["holdUntil"] = 0
    runner.schedule()
    view = runner.list_jobs([jid])[0]
    assert (view["status"], view["errorKind"]) == ("failed", "other")
    assert engine.check_only == [False, True]
    assert engine.calls[-1][2] == THREAD
    assert runner.jobs[jid]["attempts"] == 1  # dò lại không tính là một lượt mới


def test_progress_never_goes_back_within_a_run(make_runner):
    """D40 (N8): khảo sát 26/12 thấy 44% → 10% sau lời nhắc; trong một lượt chạy tiến độ chỉ tăng, còn dòng trạng thái thì đổi."""
    engine = FakeEngine()
    runner = make_runner(engine)
    _ready(runner)
    seen = []
    engine.probe = lambda tid: seen.append((runner.jobs[tid]["progress"], runner.jobs[tid]["stage"]))
    _job(runner, "DROP")
    runner.schedule()
    assert seen == [(50, "Chờ Muse nhận việc · đã nhắc 1/3")]  # 50 → 44 → 10: giữ mức cao nhất


def test_a_fallback_video_keeps_muses_note_in_the_view(make_runner):
    """D41 T2: the note of a fallback video goes through the runner to the app."""
    runner = make_runner()
    _ready(runner)
    jid = _job(runner, "FALLBACK")
    runner.schedule()
    view = runner.list_jobs([jid])[0]
    assert (view["status"], view["note"]) == ("done", "Muse gửi bản thay thế: cận cảnh sản phẩm.")


# ------------------------------------------------------------------ D41 T5: lấy lại video đã có trong thread
RECHECK = "https://muse.ai/thread/4e3dbde4-2db6-45ac-95f7-501e8e863186"


def test_a_recheck_job_only_looks_at_its_thread_and_takes_the_video(make_runner):
    engine = FakeEngine()
    runner = make_runner(engine)
    _ready(runner)
    jid = runner.add_job({"account_id": "gmail-1", "prompt": "LATE lấy lại video", "recheck": RECHECK, "images": []})
    job = runner.jobs[jid]
    assert (job["conv"], job["checkOnly"], job["anyBrief"]) == (RECHECK, True, True)
    runner.schedule()
    assert runner.list_jobs([jid])[0]["status"] == "done"
    assert engine.check_only == [True] and engine.calls[0][2] == RECHECK


def test_a_recheck_with_no_video_fails_without_a_late_check_or_retry(make_runner):
    engine = FakeEngine()
    runner = make_runner(engine)
    _ready(runner)
    jid = runner.add_job({"account_id": "gmail-1", "prompt": "STALL", "recheck": RECHECK})
    runner.schedule()
    view = runner.list_jobs([jid])[0]
    assert (view["status"], view["errorKind"]) == ("failed", "other") and len(engine.calls) == 1


def test_a_recheck_is_taken_even_while_the_account_rests_on_quota(make_runner):
    runner = make_runner()
    _ready(runner)
    runner.accounts["gmail-1"]["cool"] = {"until": time.time() + 3600, "reason": "weekly", "kind": "quota", "msg": "", "at": time.time()}
    assert runner.add_job({"account_id": "gmail-1", "prompt": "LATE", "recheck": RECHECK})


def test_a_recheck_must_be_a_muse_thread(make_runner):
    runner = make_runner()
    _ready(runner)
    with pytest.raises(ValueError, match="thread"):
        runner.add_job({"account_id": "gmail-1", "prompt": "x", "recheck": "https://example.com/thread/1"})
