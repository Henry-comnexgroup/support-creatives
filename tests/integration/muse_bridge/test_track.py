"""muse-bridge B8: following tool-muse jobs: progress, the video back in chat, three errors."""

from collections.abc import Callable
from datetime import timedelta

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.chat import service as chat_service
from app.modules.chat.models import Message
from app.modules.identity import clock
from app.modules.identity.models import User
from app.modules.media.models import MediaItem
from app.modules.muse_bridge.models import MuseJob
from app.modules.muse_bridge.worker import Worker, worker_of
from app.modules.muse_login.models import MuseAccountRow
from tests.integration.muse_bridge.conftest import FIXTURES, Bridge, add_muse_gmail
from tests.integration.muse_bridge.test_send import _conversation, _send

VIDEO = (FIXTURES / "clip.mp4").read_bytes()


def _sent(
    bridge: Bridge,
    client_as: Callable[[User], TestClient],
    db: Session,
    email: str = "a@gmail.com",
    kind: str = "video",
):
    gid = add_muse_gmail(bridge.app, email)
    owner, cid = _conversation(bridge, db, gid, kind=kind)
    _send(client_as(owner), cid, "Cảnh A")
    bridge.drain()
    db.expire_all()
    job = db.scalars(select(MuseJob).order_by(MuseJob.id.desc())).first()
    return owner, cid, gid, job


def _messages(db: Session, cid: int) -> list[Message]:
    db.expire_all()
    return list(
        db.scalars(select(Message).where(Message.conversation_id == cid).order_by(Message.id))
    )


def test_progress_shows_under_the_message(bridge: Bridge, client_as, db: Session) -> None:
    _owner, cid, _gid, job = _sent(bridge, client_as, db)
    bridge.fake.run(job.runner_job_id, stage="Đang render", progress=45)

    worker_of(bridge.app).track_now()

    [message] = _messages(db, cid)
    assert (message.status, message.delivery_note) == (
        "sending",
        "Đang render · 45% · Không kèm ảnh tham chiếu: Muse tạo video chỉ từ chữ",
    )
    assert db.get(MuseJob, job.id).thread_url == "https://muse.ai/thread/t1"


def test_a_finished_video_comes_back_as_an_incoming_message(
    bridge: Bridge, client_as, db: Session
) -> None:
    _owner, cid, _gid, job = _sent(bridge, client_as, db, "a@gmail.com")
    runner_id = job.runner_job_id
    bridge.fake.finish(runner_id, VIDEO)

    worker_of(bridge.app).track_now()

    sent, received = _messages(db, cid)
    assert (sent.status, sent.external_id, sent.delivery_note) == ("sent", runner_id, None)
    assert (received.direction, received.body, received.external_id) == (
        "in",
        "Video Muse · 10 giây · a@gmail.com",
        f"{runner_id}-video",
    )
    [link] = received.media_links
    item = db.get(MediaItem, link.media_id)
    assert (item.kind, item.source, item.original_name) == (
        "video",
        "incoming",
        f"muse-{cid}-{sent.id}.mp4",
    )
    done = db.get(MuseJob, job.id)
    assert (done.status, done.result_media_id) == ("done", item.id)
    assert bridge.fake.acked == [runner_id]


def test_logout_says_the_cookie_expired_and_marks_the_gmail(
    bridge: Bridge, client_as, db: Session
) -> None:
    _owner, cid, gid, job = _sent(bridge, client_as, db, "a@gmail.com")
    bridge.fake.fail(job.runner_job_id, "logout", error="Muse đã đăng xuất")

    worker_of(bridge.app).track_now()

    [message] = _messages(db, cid)
    assert message.status == "failed"
    assert (
        message.error == "Cookie Muse của a@gmail.com đã hết hạn. "
        "Chọn Gmail khác, hoặc bấm Gửi lại để đăng nhập lại."
    )
    assert db.get(MuseAccountRow, gid).state == "expired"
    assert db.get(MuseJob, job.id).error_kind == "logout"
    assert bridge.fake.acked == [job.runner_job_id]


def test_a_checkpoint_says_meta_holds_the_gmail_and_turns_it_to_verify(
    bridge: Bridge, client_as, db: Session
) -> None:
    from app.modules.gmail_accounts.models import GmailAccount
    from app.modules.muse_login.errors import HELD_TEXT

    _owner, cid, gid, job = _sent(bridge, client_as, db, "a@gmail.com")
    add_muse_gmail(bridge.app, "b@gmail.com")  # another Gmail can take the send
    bridge.fake.fail(job.runner_job_id, "checkpoint", error="Meta đang bắt xác minh tài khoản")

    worker_of(bridge.app).track_now()

    [message] = _messages(db, cid)
    assert message.status == "failed"
    assert message.error == (
        'Meta đang bắt xác minh a@gmail.com. Gmail này đã chuyển sang "Cần xác minh" để xử lý '
        "tay; trong lúc chờ, chọn Gmail khác rồi bấm Gửi lại."
    )
    db.expire_all()
    assert db.get(GmailAccount, gid).status == "verify"
    account = db.get(MuseAccountRow, gid)
    assert (account.state, account.state_message) == ("login_failed", HELD_TEXT)
    assert db.get(MuseJob, job.id).error_kind == "other"  # the column's CHECK has no checkpoint
    assert bridge.fake.acked == [job.runner_job_id]


def test_a_checkpoint_with_no_other_gmail_says_to_add_one(
    bridge: Bridge, client_as, db: Session
) -> None:
    _owner, cid, _gid, job = _sent(bridge, client_as, db, "a@gmail.com")
    bridge.fake.fail(job.runner_job_id, "checkpoint", error="Meta đang bắt xác minh tài khoản")

    worker_of(bridge.app).track_now()

    [message] = _messages(db, cid)
    assert message.error.endswith(
        "không còn Gmail nào khác dùng được: thêm Gmail mới, hoặc xác minh xong Gmail này "
        "rồi bấm Gửi lại."
    )


def test_weekly_and_time_quotas_block_the_gmail(bridge: Bridge, client_as, db: Session) -> None:
    until = (clock.now() + timedelta(days=6)).timestamp()
    _owner, cid, gid, job = _sent(bridge, client_as, db, "a@gmail.com")
    bridge.fake.fail(
        job.runner_job_id, "quota", until=until, reason="limit tuần", msg="weekly limit"
    )

    worker_of(bridge.app).track_now()

    [message] = _messages(db, cid)
    assert message.error.startswith("a@gmail.com đã hết lượt video tuần này, dùng lại từ ")
    row = db.get(MuseAccountRow, gid)
    assert (row.block_kind, row.block_message) == ("week", "weekly limit")

    soon = (clock.now() + timedelta(hours=2)).timestamp()
    _o, cid2, gid2, job2 = _sent(bridge, client_as, db, "b@gmail.com")
    bridge.fake.fail(job2.runner_job_id, "quota", until=soon, reason="Muse hẹn giờ")
    worker_of(bridge.app).track_now()
    assert _messages(db, cid2)[0].error.startswith("b@gmail.com đang hết lượt, dùng lại từ ")
    assert db.get(MuseAccountRow, gid2).block_kind == "time"


def test_other_errors_show_tool_muses_words(bridge: Bridge, client_as, db: Session) -> None:
    _owner, cid, _gid, job = _sent(bridge, client_as, db)
    bridge.fake.fail(
        job.runner_job_id, "refusal", error="Muse từ chối nội dung: I can't help with that"
    )

    worker_of(bridge.app).track_now()

    assert _messages(db, cid)[0].error == "Muse từ chối nội dung: I can't help with that"
    assert db.get(MuseJob, job.id).error_kind == "other"


def test_a_job_tool_muse_lost_fails_and_a_cancelled_one_says_so(
    bridge: Bridge, client_as, db: Session
) -> None:
    _owner, cid, _gid, job = _sent(bridge, client_as, db)
    bridge.fake.jobs.pop(job.runner_job_id)
    worker_of(bridge.app).track_now()
    assert "tool-muse không còn việc này" in _messages(db, cid)[0].error

    _o, cid2, _g, job2 = _sent(bridge, client_as, db, "b@gmail.com")
    bridge.fake.jobs[job2.runner_job_id]["status"] = "cancelled"
    worker_of(bridge.app).track_now()
    assert _messages(db, cid2)[0].error == "Việc bị hủy trên tool-muse."


def test_after_a_restart_a_new_worker_still_brings_the_video(
    bridge: Bridge, client_as, db: Session
) -> None:
    _owner, cid, _gid, job = _sent(bridge, client_as, db)
    bridge.fake.finish(job.runner_job_id, VIDEO)

    Worker(bridge.app).track_now()  # what the tracker thread of a restarted app does

    assert [m.direction for m in _messages(db, cid)] == ["out", "in"]


def test_tool_muse_down_while_tracking_waits_for_the_next_round(
    bridge: Bridge, client_as, db: Session
) -> None:
    _owner, cid, _gid, job = _sent(bridge, client_as, db)
    bridge.fake.down = True
    worker_of(bridge.app).track_now()
    assert _messages(db, cid)[0].status == "sending"
    assert db.get(MuseJob, job.id).status == "queued"


def test_a_conversation_deleted_mid_way_is_cleaned_on_tool_muse(
    bridge: Bridge, client_as, db: Session
) -> None:
    owner, cid, _gid, job = _sent(bridge, client_as, db)
    runner_id = job.runner_job_id
    chat_service.delete_conversation(db, owner.id, cid)

    worker_of(bridge.app).track_now()  # still queued on tool-muse: cancel it
    assert bridge.fake.jobs[runner_id]["status"] == "cancelled"
    worker_of(bridge.app).track_now()  # stopped: clean it up and forget the job

    db.expire_all()
    assert bridge.fake.acked == [runner_id]
    assert db.scalars(select(MuseJob)).all() == []


def test_threads_start_and_stop_with_the_app(muse_on: FastAPI) -> None:
    worker = worker_of(muse_on)
    with TestClient(muse_on):
        assert {t.name for t in worker._threads} == {"muse-bridge-send", "muse-bridge-track"}
        assert all(t.is_alive() for t in worker._threads)
    for thread in worker._threads:
        thread.join(timeout=10)
    assert not any(t.is_alive() for t in worker._threads)


PHOTO = (FIXTURES / "photo.jpg").read_bytes()


def test_a_finished_image_comes_back_as_an_incoming_message(
    bridge: Bridge, client_as, db: Session
) -> None:
    _owner, cid, _gid, job = _sent(bridge, client_as, db, "a@gmail.com", kind="image")
    runner_id = job.runner_job_id
    bridge.fake.finish_image(runner_id, PHOTO, "image/jpeg", size=(1152, 2048))

    worker_of(bridge.app).track_now()

    sent, received = _messages(db, cid)
    assert (sent.status, sent.external_id) == ("sent", runner_id)
    assert (received.direction, received.body, received.external_id) == (
        "in",
        "Ảnh Muse · 9:16 · a@gmail.com",
        f"{runner_id}-image",
    )
    [link] = received.media_links
    item = db.get(MediaItem, link.media_id)
    assert (item.kind, item.source, item.original_name) == (
        "image",
        "incoming",
        f"muse-{cid}-{sent.id}.jpg",
    )
    assert db.get(MuseJob, job.id).result_media_id == item.id
    assert bridge.fake.acked == [runner_id]


def test_a_job_keeps_its_kind_when_the_conversation_changes(
    bridge: Bridge, client_as, db: Session
) -> None:
    from app.modules.muse_bridge.models import MuseConversation

    _owner, cid, _gid, job = _sent(bridge, client_as, db, kind="video")
    db.get(MuseConversation, cid).kind = "image"  # switched while the video renders
    db.commit()
    bridge.fake.finish(job.runner_job_id, VIDEO)

    worker_of(bridge.app).track_now()

    _sent_message, received = _messages(db, cid)
    assert received.body.startswith("Video Muse")


def test_an_image_quota_on_a_job_says_image_and_does_not_block(
    bridge: Bridge, client_as, db: Session
) -> None:
    _owner, cid, gid, job = _sent(bridge, client_as, db, kind="image")
    until = (clock.now() + timedelta(hours=5)).timestamp()
    bridge.fake.fail(job.runner_job_id, "quota", until=until, reason="limit 24 giờ")

    worker_of(bridge.app).track_now()

    [message] = _messages(db, cid)
    assert message.status == "failed" and "hết lượt ảnh" in message.error
    assert db.get(MuseAccountRow, gid).blocked_until is None


NOTE = "Bản có người mẫu bị chặn. Mình gửi bản quay cận cảnh sản phẩm."


def test_a_fallback_video_shows_muses_note_under_it(bridge: Bridge, client_as, db: Session) -> None:
    """D41 T2: Muse could not make the scene asked and sent a fallback video, with a note."""
    _owner, cid, _gid, job = _sent(bridge, client_as, db, "a@gmail.com")
    bridge.fake.finish(job.runner_job_id, VIDEO)
    bridge.fake.jobs[job.runner_job_id]["note"] = NOTE

    worker_of(bridge.app).track_now()

    _sent_message, received = _messages(db, cid)
    assert received.body == f"Video Muse · 10 giây · a@gmail.com\nMuse: {NOTE}"
