"""muse-history H3: every message to Muse carries the conversation so far, whichever Gmail sends."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.muse_bridge import errors, history
from app.modules.muse_bridge.models import MuseConversation, MuseJob
from app.modules.muse_bridge.worker import worker_of
from tests.integration.muse_bridge.conftest import FIXTURES, Bridge, add_muse_gmail, store
from tests.integration.muse_bridge.test_retry import _last, _retry
from tests.integration.muse_bridge.test_send import _conversation, _send


def _finish_last(bridge: Bridge) -> None:
    """tool-muse finishes the newest job and the tracker delivers the video."""
    runner_id = f"j-{len(bridge.fake.submitted())}"
    bridge.fake.finish(runner_id, (FIXTURES / "clip.mp4").read_bytes())
    worker_of(bridge.app).track_now()


def _use(db: Session, cid: int, gmail_id: int) -> None:
    row = db.get(MuseConversation, cid)
    row.gmail_account_id = gmail_id
    db.commit()


def test_a_first_message_goes_as_it_is(bridge: Bridge, client_as, db: Session) -> None:
    owner, cid = _conversation(bridge, db, add_muse_gmail(bridge.app))
    _send(client_as(owner), cid, "Cảnh A")
    bridge.drain()
    [job] = bridge.fake.submitted()
    assert job["prompt"] == "Cảnh A" and job["images"] == []
    assert _last(db).delivery_note == errors.with_no_references("Đã gửi tool-muse", "video", 0)


def test_after_changing_gmail_the_next_messages_carry_the_conversation(
    bridge: Bridge, client_as, db: Session
) -> None:
    a = add_muse_gmail(bridge.app, "a@gmail.com")
    b = add_muse_gmail(bridge.app, "b@gmail.com")
    owner, cid = _conversation(bridge, db, a)
    client = client_as(owner)
    _send(client, cid, "Cảnh A", [store(bridge.app, "1.jpg")])
    bridge.drain()
    _finish_last(bridge)

    _use(db, cid, b)
    _send(client, cid, "Cảnh B", [store(bridge.app, "2.png", "bars.png")])
    bridge.drain()
    _, second = bridge.fake.submitted()

    assert second["account_id"] == f"gmail-{b}"
    lines = second["prompt"].splitlines()
    assert lines[0] == history.LEAD
    assert "[1] User: Cảnh A (reference images: Image 2)" in lines
    assert lines[-2:] == [history.NOW, "Cảnh B"]
    assert [i.split(",")[0] for i in second["images"]] == [
        "data:image/png;base64",  # the current message's image stays Image 1
        "data:image/jpeg;base64",
    ]
    assert _last(db).delivery_note == "Đã gửi tool-muse · đã kèm lịch sử 1 tin, 1 ảnh"

    _finish_last(bridge)
    _send(client, cid, "Cảnh C")  # still Gmail B: the history keeps coming
    bridge.drain()
    third = bridge.fake.submitted()[2]
    assert "[1] User: Cảnh A" in third["prompt"] and "[2] User: Cảnh B" in third["prompt"]


def test_gui_lai_with_another_gmail_carries_what_came_before_it(
    bridge: Bridge, client_as, db: Session
) -> None:
    a = add_muse_gmail(bridge.app, "a@gmail.com")
    b = add_muse_gmail(bridge.app, "b@gmail.com")
    owner, cid = _conversation(bridge, db, a)
    client = client_as(owner)
    _send(client, cid, "Cảnh A")
    bridge.drain()
    _finish_last(bridge)
    _send(client, cid, "Cảnh B")
    bridge.drain()
    bridge.fake.fail("j-2", "logout")
    worker_of(bridge.app).track_now()
    failed = _last(db)
    assert failed.status == "failed"
    _send(client, cid, "Cảnh C")  # sent later; "Gửi lại" on B must not see it

    _use(db, cid, b)
    _retry(client, failed)
    bridge.drain()
    retried = bridge.fake.submitted()[-1]

    assert retried["account_id"] == f"gmail-{b}"
    assert "[1] User: Cảnh A" in retried["prompt"]
    assert "Cảnh C" not in retried["prompt"]
    assert retried["prompt"].count("Cảnh B") == 1  # the message itself is not its own history


def test_a_message_muse_refused_stays_in_the_history(
    bridge: Bridge, client_as, db: Session
) -> None:
    owner, cid = _conversation(bridge, db, add_muse_gmail(bridge.app))
    client = client_as(owner)
    _send(client, cid, "Cảnh xấu")
    bridge.drain()
    bridge.fake.fail("j-1", "refusal")
    worker_of(bridge.app).track_now()
    assert db.scalars(select(MuseJob)).one().error_kind == "other"

    _send(client, cid, "Cảnh tốt")
    bridge.drain()

    prompt = bridge.fake.submitted()[1]["prompt"]
    assert "[1] User: Cảnh xấu\n[1] Result: Muse produced no video" in prompt


def test_a_logout_failure_is_not_history(bridge: Bridge, client_as, db: Session) -> None:
    owner, cid = _conversation(bridge, db, add_muse_gmail(bridge.app))
    client = client_as(owner)
    _send(client, cid, "Cảnh A")
    bridge.drain()
    bridge.fake.fail("j-1", "logout")
    worker_of(bridge.app).track_now()

    _send(client, cid, "Cảnh B")
    bridge.drain()

    assert bridge.fake.submitted()[1]["prompt"] == "Cảnh B"
