"""muse-bridge B7: a chat message goes to tool-muse (steps 4.1-4.6 of SPEC-muse-bridge.md)."""

import base64
import json
from collections.abc import Callable
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.chat.models import Message
from app.modules.chat.service import create_conversation
from app.modules.identity import clock
from app.modules.identity.models import User
from app.modules.muse_bridge.models import MuseConversation, MuseJob
from app.modules.muse_login.errors import LoginFailed
from app.modules.muse_login.models import MuseAccountRow
from tests.integration.chat.conftest import member
from tests.integration.muse_bridge.conftest import COOKIES, Bridge, add_muse_gmail, store


def _conversation(
    bridge: Bridge, db: Session, gmail_id: int | None, ratio: str = "9:16", kind: str = "video"
) -> tuple[User, int]:
    owner = member(bridge.app)
    conversation = create_conversation(db, owner.id)
    db.add(
        MuseConversation(
            conversation_id=conversation.id, gmail_account_id=gmail_id, ratio=ratio, kind=kind
        )
    )
    db.commit()
    return owner, conversation.id


def _send(client: TestClient, conversation_id: int, body: str, media: list[int] = ()) -> Message:
    response = client.post(
        f"/chat/{conversation_id}/messages",
        data={"body": body, "media_ids": [str(m) for m in media]},
    )
    assert response.status_code == 201, response.text
    return response


def _message(db: Session) -> Message:
    db.expire_all()
    return db.scalars(select(Message).order_by(Message.id.desc())).first()


def test_a_message_goes_to_tool_muse_with_its_images_in_order(
    bridge: Bridge, client_as: Callable[[User], TestClient], db: Session
) -> None:
    gid = add_muse_gmail(bridge.app, "a@gmail.com")
    owner, cid = _conversation(bridge, db, gid, ratio="16:9")
    first, second = store(bridge.app, "1.jpg"), store(bridge.app, "2.png", "bars.png")

    _send(client_as(owner), cid, "Cảnh A: vuốt quai", [first, second])
    bridge.drain()

    account = bridge.fake.accounts["gmail-" + str(gid)]
    assert (account["name"], account["cookies"]) == ("a@gmail.com", COOKIES)
    assert account["proxy"].startswith("socks5://u:p@10.0.0.1:")
    [job] = bridge.fake.submitted()
    assert (job["account_id"], job["prompt"], job["duration"], job["ratio"]) == (
        f"gmail-{gid}",
        "Cảnh A: vuốt quai",
        10,
        "16:9",
    )
    assert job["images"][0].startswith("data:image/jpeg;base64,") and job["images"][1].startswith(
        "data:image/png;base64,"
    )
    assert base64.b64decode(job["images"][1].split(",", 1)[1]).startswith(b"\x89PNG")
    message = _message(db)
    assert (message.status, message.delivery_note) == ("sending", "Đã gửi tool-muse")
    assert job["ref"] == f"msg-{message.id}"
    stored = db.scalars(select(MuseJob)).one()
    assert (stored.status, stored.runner_job_id, stored.gmail_account_id) == ("queued", "j-1", gid)


def test_a_conversation_without_a_gmail_stays_saved(bridge: Bridge, client_as, db: Session) -> None:
    owner, cid = _conversation(bridge, db, None)
    _send(client_as(owner), cid, "chỉ lưu")
    bridge.drain()
    assert _message(db).status == "saved"
    assert bridge.fake.requests == []


def test_what_muse_cannot_take_fails_before_tool_muse(
    bridge: Bridge, client_as, db: Session
) -> None:
    owner, cid = _conversation(bridge, db, add_muse_gmail(bridge.app))
    clip = store(bridge.app, "clip.mp4", "clip.mp4")
    _send(client_as(owner), cid, "có video", [clip])
    bridge.drain()
    message = _message(db)
    assert message.status == "failed"
    assert message.error == "Muse chỉ nhận ảnh tham chiếu, không nhận video: clip.mp4"
    assert bridge.fake.requests == []


def test_a_resting_gmail_fails_at_once_with_the_quota_sentence(
    bridge: Bridge, client_as, db: Session
) -> None:
    until = clock.now() + timedelta(days=2)
    gid = add_muse_gmail(bridge.app, "a@gmail.com", blocked_until=until, block_kind="week")
    owner, cid = _conversation(bridge, db, gid)
    _send(client_as(owner), cid, "cảnh A")
    bridge.drain()
    message = _message(db)
    assert message.status == "failed"
    assert message.error.startswith("a@gmail.com đã hết lượt video tuần này, dùng lại từ ")
    assert bridge.fake.requests == []
    assert db.scalars(select(MuseJob)).one().error_kind == "quota_week"


def test_tool_muse_problems_are_shown(bridge: Bridge, client_as, db: Session) -> None:
    gid = add_muse_gmail(bridge.app)
    owner, cid = _conversation(bridge, db, gid)
    client = client_as(owner)
    cases = [
        (
            lambda: setattr(bridge.fake, "down", True),
            "Không kết nối được tool-muse ở http://tool-muse:8766",
        ),
        (
            lambda: setattr(bridge.fake, "token", "x" * 32),
            "Token tool-muse không khớp (SC_TOOL_MUSE_TOKEN)",
        ),
        (lambda: setattr(bridge.fake, "muse_ok", False), "tool-muse chưa nạp được engine Muse."),
    ]
    for setup, text in cases:
        bridge.fake.down, bridge.fake.token, bridge.fake.muse_ok = False, "t" * 32, True
        setup()
        _send(client, cid, "cảnh A")
        bridge.drain()
        assert (_message(db).status, _message(db).error) == ("failed", text)


def test_a_failed_login_is_shown(bridge: Bridge, client_as, db: Session, monkeypatch) -> None:
    def broken(app, gmail_id, on_stage=None):  # type: ignore[no-untyped-def]
        raise LoginFailed("Sai mật khẩu")

    monkeypatch.setattr("app.modules.muse_login.service.ensure_cookies", broken)
    owner, cid = _conversation(bridge, db, add_muse_gmail(bridge.app))
    _send(client_as(owner), cid, "cảnh A")
    bridge.drain()
    assert _message(db).error == "Đăng nhập Muse lỗi: Sai mật khẩu"


def test_a_login_meta_holds_says_so_and_not_login_failed(
    bridge: Bridge, client_as, db: Session, monkeypatch
) -> None:
    from app.modules.muse_login.errors import CHECKPOINT_TEXT, Checkpoint

    def held(app, gmail_id, on_stage=None):  # type: ignore[no-untyped-def]
        raise Checkpoint("checkpoint")

    monkeypatch.setattr("app.modules.muse_login.service.ensure_cookies", held)
    gid = add_muse_gmail(bridge.app, "a@gmail.com")
    owner, cid = _conversation(bridge, db, gid)
    _send(client_as(owner), cid, "cảnh A")
    bridge.drain()

    error = _message(db).error
    assert error.startswith('Meta đang bắt xác minh a@gmail.com. Gmail này đã chuyển sang "Cần')
    assert "Đăng nhập Muse lỗi" not in error
    db.expire_all()
    assert db.get(MuseAccountRow, gid).state_message == CHECKPOINT_TEXT  # muse-login's own words
    assert bridge.fake.submitted() == []


def test_a_dead_session_in_tool_muse_logs_in_again_once(
    bridge: Bridge, client_as, db: Session
) -> None:
    gid = add_muse_gmail(bridge.app)
    owner, cid = _conversation(bridge, db, gid)
    bridge.fake.accounts[f"gmail-{gid}"] = {"id": f"gmail-{gid}", "status": "die"}

    original = bridge.fake._handle

    def revive(request):  # tool-muse marks the account alive again once it gets the new cookie
        response = original(request)
        if request.method == "PUT" and len(bridge.logins) >= 2:
            bridge.fake.accounts[f"gmail-{gid}"]["status"] = ""
        return response

    bridge.fake._handle = revive
    bridge.app.state.tool_muse_transport = bridge.fake.transport()
    _send(client_as(owner), cid, "cảnh A")
    bridge.drain()

    assert bridge.logins == [gid, gid]
    assert db.get(MuseAccountRow, gid).state == "expired"  # marked before logging in again
    assert len(bridge.fake.submitted()) == 1


def test_a_409_from_tool_muse_rests_the_gmail(bridge: Bridge, client_as, db: Session) -> None:
    gid = add_muse_gmail(bridge.app, "a@gmail.com")
    owner, cid = _conversation(bridge, db, gid)
    until = (clock.now() + timedelta(hours=3)).timestamp()
    bridge.fake.accounts[f"gmail-{gid}"] = {"id": f"gmail-{gid}", "status": ""}
    bridge.fake.rest(
        f"gmail-{gid}", "quota", until=until, reason="Muse hẹn giờ", msg="try again in 3 hours"
    )

    _send(client_as(owner), cid, "cảnh A")
    bridge.drain()

    assert _message(db).error.startswith("a@gmail.com đang hết lượt, dùng lại từ ")
    row = db.get(MuseAccountRow, gid)
    assert (row.block_kind, row.block_message) == ("time", "try again in 3 hours")
    assert row.blocked_until is not None


def test_requests_never_carry_secrets_in_logs(
    bridge: Bridge, client_as, db: Session, caplog
) -> None:
    owner, cid = _conversation(bridge, db, add_muse_gmail(bridge.app))
    _send(client_as(owner), cid, "cảnh A", [store(bridge.app, "1.jpg")])
    bridge.drain()
    text = caplog.text
    assert "t" * 32 not in text and "hatch_sess" not in text and "base64," not in text
    assert json.loads(bridge.fake.requests[-1].content)["ref"].startswith("msg-")


def test_an_image_conversation_sends_an_image_job(bridge: Bridge, client_as, db: Session) -> None:
    gid = add_muse_gmail(bridge.app, "a@gmail.com")
    owner, cid = _conversation(bridge, db, gid, ratio="9:16", kind="image")

    _send(client_as(owner), cid, "Ảnh A: phụ nữ có tuổi", [store(bridge.app, "1.jpg")])
    bridge.drain()

    [job] = bridge.fake.submitted()
    assert (job["kind"], job["ratio"], len(job["images"]), "duration" in job) == (
        "image",
        "9:16",
        1,
        False,
    )
    assert db.scalars(select(MuseJob)).one().kind == "image"
    assert _message(db).status == "sending"


def test_a_video_quota_on_the_gmail_does_not_stop_an_image(
    bridge: Bridge, client_as, db: Session
) -> None:
    gid = add_muse_gmail(
        bridge.app, "a@gmail.com", blocked_until=clock.now() + timedelta(days=5), block_kind="week"
    )
    owner, cid = _conversation(bridge, db, gid, kind="image")

    _send(client_as(owner), cid, "Ảnh A")
    bridge.drain()

    assert [job["kind"] for job in bridge.fake.submitted()] == ["image"]
    assert _message(db).status == "sending"


def test_an_image_quota_in_tool_muse_fails_without_blocking_the_gmail(
    bridge: Bridge, client_as, db: Session
) -> None:
    gid = add_muse_gmail(bridge.app, "a@gmail.com")
    bridge.fake.rest_images(
        f"gmail-{gid}", until=(clock.now() + timedelta(hours=3)).timestamp(), reason="limit 24 giờ"
    )
    owner, cid = _conversation(bridge, db, gid, kind="image")

    _send(client_as(owner), cid, "Ảnh A")
    bridge.drain()

    message = _message(db)
    assert message.status == "failed" and "đã hết lượt ảnh, dùng lại từ" in message.error
    db.expire_all()
    assert db.get(MuseAccountRow, gid).blocked_until is None


NO_REFS = " · Không kèm ảnh tham chiếu: Muse tạo video chỉ từ chữ"


def test_a_video_without_images_says_so_under_the_message(
    bridge: Bridge, client_as, db: Session
) -> None:
    gid = add_muse_gmail(bridge.app, "a@gmail.com")
    owner, cid = _conversation(bridge, db, gid)
    client = client_as(owner)

    _send(client, cid, "Video quảng cáo áo lót")
    bridge.drain()
    words_only = _message(db).delivery_note
    _send(client, cid, "Video từ ảnh", [store(bridge.app, "1.jpg")])
    bridge.drain()
    with_image = _message(db).delivery_note

    assert words_only == "Đã gửi tool-muse" + NO_REFS
    assert with_image == "Đã gửi tool-muse"


def test_an_image_without_references_has_no_such_note(
    bridge: Bridge, client_as, db: Session
) -> None:
    gid = add_muse_gmail(bridge.app, "a@gmail.com")
    owner, cid = _conversation(bridge, db, gid, kind="image")

    _send(client_as(owner), cid, "Ảnh A")
    bridge.drain()

    assert _message(db).delivery_note == "Đã gửi tool-muse"


NONE_LEFT = "Không còn Gmail nào còn lượt: thêm Gmail mới, hoặc đợi tới lúc đó rồi bấm Gửi lại."


def test_with_no_other_gmail_left_the_quota_sentence_says_so(
    bridge: Bridge, client_as, db: Session
) -> None:
    gid = add_muse_gmail(
        bridge.app, "a@gmail.com", blocked_until=clock.now() + timedelta(days=5), block_kind="week"
    )
    owner, cid = _conversation(bridge, db, gid)

    _send(client_as(owner), cid, "Cảnh A")
    bridge.drain()

    error = _message(db).error
    assert error.startswith("a@gmail.com đã hết lượt video tuần này, dùng lại từ ")
    assert error.endswith(NONE_LEFT)


def test_with_another_usable_gmail_the_quota_sentence_asks_to_pick_it(
    bridge: Bridge, client_as, db: Session
) -> None:
    gid = add_muse_gmail(
        bridge.app, "a@gmail.com", blocked_until=clock.now() + timedelta(days=5), block_kind="week"
    )
    add_muse_gmail(bridge.app, "b@gmail.com")
    owner, cid = _conversation(bridge, db, gid)

    _send(client_as(owner), cid, "Cảnh A")
    bridge.drain()

    assert _message(db).error.endswith("Chọn Gmail khác rồi bấm Gửi lại.")


def test_a_resting_other_gmail_does_not_count_for_a_video(
    bridge: Bridge, client_as, db: Session
) -> None:
    later = clock.now() + timedelta(days=5)
    gid = add_muse_gmail(bridge.app, "a@gmail.com", blocked_until=later, block_kind="week")
    add_muse_gmail(bridge.app, "b@gmail.com", blocked_until=later, block_kind="time")
    owner, cid = _conversation(bridge, db, gid)

    _send(client_as(owner), cid, "Cảnh A")
    bridge.drain()

    assert _message(db).error.endswith(NONE_LEFT)


# ----- antidetect-audit T17: cookies Meta holds never go to tool-muse, nor log in again -----

HELD_COOKIES = [
    {"name": "hatch_sess", "value": "s", "domain": ".muse.ai", "path": "/"},
    {"name": "__Host-hatch_checkpoint_resume", "value": "r", "domain": "muse.ai", "path": "/"},
]


def test_cookies_carrying_meta_s_checkpoint_stop_the_send_before_tool_muse(
    bridge: Bridge, client_as, db: Session, monkeypatch
) -> None:
    gid = add_muse_gmail(bridge.app, "a@gmail.com")
    owner, cid = _conversation(bridge, db, gid)

    def held(app, gmail_id, on_stage=None):  # type: ignore[no-untyped-def]
        bridge.logins.append(gmail_id)
        return HELD_COOKIES

    monkeypatch.setattr("app.modules.muse_login.service.ensure_cookies", held)
    _send(client_as(owner), cid, "cảnh A")
    bridge.drain()

    assert bridge.logins == [gid]  # no second login
    assert bridge.fake.accounts.get(f"gmail-{gid}") is None  # the cookies never reached tool-muse
    assert bridge.fake.submitted() == []
    error = _message(db).error
    assert error.startswith('Meta đang bắt xác minh a@gmail.com. Gmail này đã chuyển sang "Cần')
    db.expire_all()
    from app.modules.gmail_accounts.models import GmailAccount

    assert db.get(GmailAccount, gid).status == "verify"  # D37's "Cần xác minh"


def test_a_dead_session_whose_new_cookies_are_held_stops_without_a_third_try(
    bridge: Bridge, client_as, db: Session, monkeypatch
) -> None:
    gid = add_muse_gmail(bridge.app)
    owner, cid = _conversation(bridge, db, gid)
    bridge.fake.accounts[f"gmail-{gid}"] = {"id": f"gmail-{gid}", "status": "die"}
    answers = iter([COOKIES, HELD_COOKIES])

    def login(app, gmail_id, on_stage=None):  # type: ignore[no-untyped-def]
        bridge.logins.append(gmail_id)
        return next(answers)

    monkeypatch.setattr("app.modules.muse_login.service.ensure_cookies", login)
    _send(client_as(owner), cid, "cảnh A")
    bridge.drain()

    assert bridge.logins == [gid, gid]
    assert bridge.fake.submitted() == []
    assert _message(db).error.startswith("Meta đang bắt xác minh")


# ----- antidetect-audit T20: tool-muse's Chrome gets the profile's time zone and language -----


class _GeoUS:
    def country_of(self, ip: str) -> str | None:
        return "US"

    def timezone_of(self, ip: str) -> str | None:
        return "America/Chicago" if ip == "203.0.113.7" else None


def _with_exit(app, gid: int, exit_ip: str | None, country: str | None) -> None:  # type: ignore[no-untyped-def]
    from app.modules.profiles.models import Profile, ProfileGmailAccount
    from app.modules.proxies.models import Proxy

    with app.state.sessionmaker() as db:
        link = db.scalar(
            select(ProfileGmailAccount).where(ProfileGmailAccount.gmail_account_id == gid)
        )
        profile = db.get(Profile, link.profile_id)
        proxy = db.get(Proxy, profile.proxy_id)
        proxy.exit_ip, proxy.country_code = exit_ip, country
        db.commit()


def test_the_account_carries_the_exit_s_time_zone_and_main_language(
    bridge: Bridge, client_as, db: Session
) -> None:
    bridge.app.state.geoip = _GeoUS()
    gid = add_muse_gmail(bridge.app)
    _with_exit(bridge.app, gid, "203.0.113.7", "US")
    owner, cid = _conversation(bridge, db, gid)

    _send(client_as(owner), cid, "cảnh A")
    bridge.drain()

    account = bridge.fake.accounts[f"gmail-{gid}"]
    assert (account["timezone"], account["locale"]) == ("America/Chicago", "en-US")


def test_without_an_exit_ip_nothing_is_sent_and_tool_muse_keeps_its_own(
    bridge: Bridge, client_as, db: Session
) -> None:
    bridge.app.state.geoip = _GeoUS()
    gid = add_muse_gmail(bridge.app)
    _with_exit(bridge.app, gid, None, None)
    owner, cid = _conversation(bridge, db, gid)

    _send(client_as(owner), cid, "cảnh A")
    bridge.drain()

    account = bridge.fake.accounts[f"gmail-{gid}"]
    assert "timezone" not in account and "locale" not in account
