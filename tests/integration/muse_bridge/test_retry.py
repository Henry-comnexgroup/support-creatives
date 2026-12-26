"""muse-bridge B9: "Gửi lại" sends the same text and images with the current Gmail."""

from collections.abc import Callable
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.chat.models import Message
from app.modules.identity import clock
from app.modules.identity.models import User
from app.modules.muse_bridge.models import MuseConversation, MuseJob
from app.modules.muse_bridge.worker import worker_of
from tests.integration.muse_bridge.conftest import Bridge, add_muse_gmail, store
from tests.integration.muse_bridge.test_send import _conversation, _send


def _last(db: Session) -> Message:
    db.expire_all()
    return db.scalars(select(Message).order_by(Message.id.desc())).first()


def _retry(client: TestClient, message: Message) -> None:
    response = client.post(f"/chat/{message.conversation_id}/messages/{message.id}/retry")
    assert response.status_code == 200, response.text


def test_after_a_logout_gui_lai_logs_in_again_and_sends(
    bridge: Bridge, client_as: Callable[[User], TestClient], db: Session
) -> None:
    gid = add_muse_gmail(bridge.app, "a@gmail.com")
    owner, cid = _conversation(bridge, db, gid)
    client = client_as(owner)
    _send(client, cid, "Cảnh A", [store(bridge.app, "1.jpg")])
    bridge.drain()
    first = db.scalars(select(MuseJob)).one()
    bridge.fake.fail(first.runner_job_id, "logout")
    worker_of(bridge.app).track_now()
    assert _last(db).status == "failed"

    _retry(client, _last(db))
    bridge.drain()

    assert bridge.logins == [gid, gid]  # muse-login asked again (the cookie is marked expired)
    first_sent, second_sent = bridge.fake.submitted()
    assert second_sent["prompt"] == "Cảnh A" and second_sent["images"] == first_sent["images"]
    jobs = db.scalars(select(MuseJob).order_by(MuseJob.id)).all()
    assert [j.status for j in jobs] == ["failed", "queued"]
    assert (_last(db).status, _last(db).delivery_note) == ("sending", "Đã gửi tool-muse")


def test_a_blocked_gmail_fails_at_once_until_another_is_picked(
    bridge: Bridge, client_as, db: Session
) -> None:
    blocked = add_muse_gmail(
        bridge.app, "a@gmail.com", blocked_until=clock.now() + timedelta(days=5), block_kind="week"
    )
    other = add_muse_gmail(bridge.app, "b@gmail.com")
    owner, cid = _conversation(bridge, db, blocked, ratio="1:1")
    client = client_as(owner)
    _send(client, cid, "Cảnh A")
    bridge.drain()
    assert _last(db).error.startswith("a@gmail.com đã hết lượt video tuần này")

    _retry(client, _last(db))
    bridge.drain()
    assert _last(db).error.startswith("a@gmail.com đã hết lượt video tuần này")
    assert bridge.fake.submitted() == []  # never reached tool-muse

    row = db.get(MuseConversation, cid)
    row.gmail_account_id = other
    db.commit()
    _retry(client, _last(db))
    bridge.drain()

    [job] = bridge.fake.submitted()
    assert (job["account_id"], job["ratio"]) == (f"gmail-{other}", "1:1")
    assert _last(db).status == "sending"


def test_gui_lai_uses_the_kind_picked_now(bridge: Bridge, client_as, db: Session) -> None:
    gid = add_muse_gmail(bridge.app, "a@gmail.com")
    owner, cid = _conversation(bridge, db, gid)
    client = client_as(owner)
    _send(client, cid, "Người phụ nữ có tuổi")
    bridge.drain()
    first = db.scalars(select(MuseJob)).one()
    bridge.fake.fail(first.runner_job_id, "other", error="lỗi lạ")
    worker_of(bridge.app).track_now()
    db.get(MuseConversation, cid).kind = "image"
    db.commit()

    _retry(client, _last(db))
    bridge.drain()

    assert [job["kind"] for job in bridge.fake.submitted()] == ["video", "image"]
    jobs = db.scalars(select(MuseJob).order_by(MuseJob.id)).all()
    assert [j.kind for j in jobs] == ["video", "image"]
