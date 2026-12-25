"""Bộ chạy với engine giả: việc gắn đúng nick, lỗi phân loại, lưu và chạy tiếp sau khi khởi động lại."""

import base64
import os
import time

import pytest

from tool_muse.runner import TOOLFAIL_ROUNDS, WEEKLY_REASON, AccountRestingError, NotFoundError, Runner, limit_until

COOKIES = [{"name": "hatch_sess", "value": "s1", "domain": ".muse.ai", "path": "/"}, {"name": "datr", "value": "d", "domain": ".facebook.com"}]
COOKIES_NEW = [{"name": "hatch_sess", "value": "s2", "domain": ".muse.ai", "path": "/"}]
PROXY = "socks5://user:pass@1.2.3.4:1080"
PNG = "data:image/png;base64," + base64.b64encode(b"\x89PNG one").decode()
THREAD = "https://muse.ai/thread/abc"


class FakeEngine:
    """submit_batch theo từ khóa trong prompt: QUOTA, LOGOUT, REFUSE, TOOLFAIL, CRASH; còn lại ra video."""

    label = "engine giả"

    def __init__(self):
        self.calls = []
        self.check = {"status": "ready", "message": ""}

    def submit_batch(self, tasks, account, settings, progress, done, error, cancels):
        for t in tasks:
            self.calls.append((account["id"], t["id"], (t.get("retryConv") or {}).get("conv")))
            progress(t["id"], 50, "Đang render", {"conv": THREAD})
            p = t["prompt"]
            if "CRASH" in p:
                raise RuntimeError("Chrome crashed")
            if "QUOTA" in p:
                error(t["id"], "Muse báo hết lượt tạo: You've reached your weekly video generation limit.", "quota")
            elif "LOGOUT" in p:
                error(t["id"], "Muse đã đăng xuất tài khoản này giữa chừng (DIE)", "logout")
            elif "REFUSE" in p:
                error(t["id"], "Muse từ chối nội dung: I can't help with that", "refusal")
            elif "TOOLFAIL" in p:
                error(t["id"], "Muse lỗi máy chủ (công cụ video) sau 3 lần tạo lại: upstream error 502", "toolfail", {"conv": THREAD})
            else:
                os.makedirs(t["outDir"], exist_ok=True)
                path = os.path.join(t["outDir"], t["id"] + ".mp4")
                with open(path, "wb") as fh:
                    fh.write(b"mp4")
                done(t["id"], {"file": t["id"] + ".mp4", "path": path, "duration": 10.0, "width": 720, "height": 1280, "conv": THREAD})

    def check_account(self, account):
        return dict(self.check)


class FakeBridges:
    def __init__(self):
        self.started, self.stopped = {}, []

    def start(self, port, up):
        self.started[port] = up

    def stop(self, port):
        self.stopped.append(port)

    def free_port(self, taken=()):
        port = 1082
        while port in taken or port in self.started:
            port += 1
        return port


@pytest.fixture
def make_runner(tmp_path):
    state = {"alive": True}

    def proxy_check(p):
        if not state["alive"]:
            return {"alive": False, "error": "không kết nối được"}
        return {"alive": True, "ip": "68.235.50.196", "country": "US", "ms": 120}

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
