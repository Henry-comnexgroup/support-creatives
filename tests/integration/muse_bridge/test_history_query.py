"""muse-history H2: which earlier messages of a conversation go into the next prompt."""

from sqlalchemy.orm import Session

from app.modules.chat.models import Message, MessageMedia
from app.modules.chat.service import create_conversation
from app.modules.muse_bridge import history, service
from app.modules.muse_bridge.models import MuseJob
from tests.integration.chat.conftest import member
from tests.integration.muse_bridge.conftest import Bridge, store


def _add(
    db: Session,
    cid: int,
    body: str,
    status: str | None,
    *,
    media: list[int] = (),
    job: tuple[str, str | None] | None = None,  # (error_kind, runner_job_id)
    direction: str = "out",
) -> Message:
    message = Message(
        conversation_id=cid,
        direction=direction,
        body=body,
        status=status,
        media_links=[MessageMedia(position=n, media_id=m) for n, m in enumerate(media)],
    )
    db.add(message)
    db.flush()
    if job is not None:
        kind, runner = job
        db.add(
            MuseJob(
                message_id=message.id,
                status="failed" if kind else "done",
                error_kind=kind,
                runner_job_id=runner,
            )
        )
    db.commit()
    return message


def test_sent_messages_and_refusals_come_oldest_first_with_their_images(
    bridge: Bridge, db: Session
) -> None:
    cid = create_conversation(db, member(bridge.app).id).id
    photo = store(bridge.app, "p.jpg")
    _add(db, cid, "one", "sent", media=[photo], job=("", "j-1"))
    _add(db, cid, "two", "failed", job=("other", "j-2"))  # Muse refused it
    current = _add(db, cid, "three", "sending")

    turns = service.history_of(db, current)

    assert [(t.body, t.outcome, len(t.images)) for t in turns] == [
        ("one", history.VIDEO, 1),
        ("two", history.NO_VIDEO, 0),
    ]


def test_what_is_the_gmails_fault_or_never_reached_muse_is_left_out(
    bridge: Bridge, db: Session
) -> None:
    cid = create_conversation(db, member(bridge.app).id).id
    _add(db, cid, "logout", "failed", job=("logout", "j-1"))
    _add(db, cid, "quota", "failed", job=("quota_week", "j-2"))
    _add(db, cid, "tool-muse down", "failed", job=("other", None))
    _add(db, cid, "saved only", "saved")
    _add(db, cid, "still sending", "sending", job=("", "j-3"))
    _add(db, cid, "from muse", None, direction="in")
    current = _add(db, cid, "now", "sending")

    assert service.history_of(db, current) == []


def test_only_messages_before_the_one_being_sent_count(bridge: Bridge, db: Session) -> None:
    cid = create_conversation(db, member(bridge.app).id).id
    first = _add(db, cid, "one", "failed", job=("logout", "j-1"))
    _add(db, cid, "two", "sent", job=("", "j-2"))
    _add(db, cid, "three", "sent", job=("", "j-3"))

    # "Send again" on the first message sees nothing; it comes before the others
    assert service.history_of(db, first) == []


def test_a_retried_message_uses_its_last_job(bridge: Bridge, db: Session) -> None:
    cid = create_conversation(db, member(bridge.app).id).id
    retried = _add(db, cid, "one", "sent", job=("logout", "j-1"))
    db.add(MuseJob(message_id=retried.id, status="done", error_kind="", runner_job_id="j-2"))
    db.commit()
    current = _add(db, cid, "now", "sending")

    assert [t.body for t in service.history_of(db, current)] == ["one"]


def test_only_the_newest_turns_are_read_and_other_conversations_stay_out(
    bridge: Bridge, db: Session
) -> None:
    owner = member(bridge.app)
    cid, other = create_conversation(db, owner.id).id, create_conversation(db, owner.id).id
    _add(db, other, "elsewhere", "sent", job=("", "j-0"))
    for n in range(history.MAX_TURNS + 2):
        _add(db, cid, f"m{n}", "sent", job=("", f"j-{n}"))
    current = _add(db, cid, "now", "sending")

    turns = service.history_of(db, current)

    assert len(turns) == history.MAX_TURNS
    assert (turns[0].body, turns[-1].body) == ("m2", f"m{history.MAX_TURNS + 1}")


def test_only_usable_images_are_kept(bridge: Bridge, db: Session) -> None:
    cid = create_conversation(db, member(bridge.app).id).id
    photo = store(bridge.app, "p.jpg")
    clip = store(bridge.app, "clip.mp4", "clip.mp4")
    _add(db, cid, "refused with a clip", "failed", media=[photo, clip], job=("other", "j-1"))
    current = _add(db, cid, "now", "sending")

    [turn] = service.history_of(db, current)

    assert [i.original_name for i in turn.images] == ["p.jpg"]


def test_an_image_send_is_remembered_as_an_image(bridge: Bridge, db: Session) -> None:
    cid = create_conversation(db, member(bridge.app).id).id
    first = _add(db, cid, "a cat", "sent", job=("", "j-1"))
    refused = _add(db, cid, "a bad cat", "failed", job=("other", "j-2"))
    for message in (first, refused):
        db.query(MuseJob).filter(MuseJob.message_id == message.id).update({"kind": "image"})
    db.commit()
    current = _add(db, cid, "now", "sending")

    turns = service.history_of(db, current)

    assert [t.outcome for t in turns] == [history.IMAGE, history.NO_IMAGE]
