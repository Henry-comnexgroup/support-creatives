"""D41 T5 (N12): fetch a video Muse made in the thread of a failed job, without sending anything."""

import pytest
from sqlalchemy.orm import Session

from app.modules.muse_bridge import service
from app.modules.muse_bridge.models import MuseJob
from app.modules.muse_bridge.worker import worker_of
from app.tools import muse as muse_tool
from tests.integration.muse_bridge.conftest import Bridge
from tests.integration.muse_bridge.test_track import VIDEO, _messages, _sent

THREAD = "https://muse.ai/thread/t1"


def _failed(bridge: Bridge, client_as, db: Session):
    _owner, cid, _gid, job = _sent(bridge, client_as, db)
    bridge.fake.run(job.runner_job_id, stage="Đang render", progress=45)  # the thread becomes known
    worker_of(bridge.app).track_now()
    bridge.fake.fail(
        job.runner_job_id, "other", "Muse không ra video sau 3 lần nhắc: Đang tạo lại video."
    )
    worker_of(bridge.app).track_now()
    db.expire_all()
    job = db.get(MuseJob, job.id)
    assert (job.status, job.thread_url) == ("failed", THREAD)
    return cid, job


def test_a_failed_video_is_fetched_from_its_thread(bridge: Bridge, client_as, db: Session) -> None:
    cid, job = _failed(bridge, client_as, db)
    old_runner = job.runner_job_id
    client = worker_of(bridge.app).client()

    text = service.recover_video(bridge.app, job.id, client)

    assert THREAD in text
    body = bridge.fake.submitted()[-1]
    assert (body["recheck"], body["kind"]) == (THREAD, "video")
    db.expire_all()
    job = db.get(MuseJob, job.id)
    assert job.status == "queued" and job.runner_job_id != old_runner
    [sent] = _messages(db, cid)
    assert (sent.status, sent.delivery_note) == ("sending", service.RECOVER_NOTE)

    bridge.fake.finish(job.runner_job_id, VIDEO)
    worker_of(bridge.app).track_now()

    sent, received = _messages(db, cid)
    assert sent.status == "sent" and received.direction == "in" and received.media_links
    assert db.get(MuseJob, job.id).status == "done"


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"status": "done"}, "chỉ lấy lại việc đã thất bại"),
        ({"kind": "image"}, "Chỉ lấy lại được video"),
        ({"thread_url": ""}, "không có thread muse.ai"),
    ],
)
def test_only_a_failed_video_with_a_thread_can_be_fetched(
    bridge: Bridge, client_as, db: Session, change: dict, reason: str
) -> None:
    _cid, job = _failed(bridge, client_as, db)
    for key, value in change.items():
        setattr(job, key, value)
    db.commit()

    with pytest.raises(service.RecoverError, match=reason):
        service.recover_video(bridge.app, job.id, worker_of(bridge.app).client())


def test_the_tool_fetches_several_jobs(bridge: Bridge, client_as, db: Session, capsys) -> None:
    _cid, job = _failed(bridge, client_as, db)

    assert muse_tool.main(["recover-video", "--job", f"{job.id},999999"], app=bridge.app) == 1

    out, err = capsys.readouterr()
    assert f"Việc #{job.id}: đang dò lại" in out
    assert "Không có việc #999999" in err
