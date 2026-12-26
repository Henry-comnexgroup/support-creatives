"""Muse tools against the in-memory tool-muse: pick a Gmail, make a video, quota, send again."""

import time
from datetime import timedelta

import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.modules.identity import clock
from app.modules.mcp.tools import chat as chat_tools
from app.modules.muse_bridge.models import MuseJob
from app.modules.muse_bridge.worker import worker_of
from tests.integration.mcp.conftest import TokenFor
from tests.integration.muse_bridge.conftest import FIXTURES, Bridge, add_muse_gmail, store
from tests.integration.muse_bridge.conftest import _app_shutdown as _app_shutdown
from tests.integration.muse_bridge.conftest import bridge as bridge
from tests.integration.muse_bridge.conftest import fake_tool_muse as fake_tool_muse
from tests.integration.muse_bridge.conftest import muse_on as muse_on
from tests.support.mcp_client import McpTestClient, error_text

VIDEO = (FIXTURES / "clip.mp4").read_bytes()
MUSER = ("muse.use", "chat.use", "media.upload", "media.view")


@pytest.fixture(autouse=True)
def _fast_polls(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(chat_tools, "POLL_SECONDS", 0.05)


def _job(bridge: Bridge, message_id: int, after: int = 0) -> MuseJob:
    """Drain the bridge until the message's job (newer than `after`) reached tool-muse."""
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        bridge.drain()
        with bridge.app.state.sessionmaker() as db:
            job = db.scalars(
                select(MuseJob)
                .where(MuseJob.message_id == message_id, MuseJob.id > after)
                .where(MuseJob.runner_job_id.is_not(None))
                .order_by(MuseJob.id.desc())
            ).first()
        if job is not None:
            return job
        time.sleep(0.02)
    raise AssertionError("the message never reached tool-muse")


def test_list_muse_gmails_shows_the_picker_states_without_secrets(
    bridge: Bridge,
    token_for: TokenFor,
) -> None:
    gid = add_muse_gmail(bridge.app, "a@gmail.com")
    until = clock.now() + timedelta(days=3)
    resting = add_muse_gmail(bridge.app, "b@gmail.com", blocked_until=until, block_kind="week")
    _, token = token_for(*MUSER)
    with McpTestClient(bridge.app, token) as mcp:
        listed = mcp.data("list_muse_gmails")
    assert listed["configured"] is True
    by_id = {g["gmail_id"]: g for g in listed["gmails"]}
    assert by_id[gid]["email"] == "a@gmail.com"
    assert by_id[gid]["label"] == "sẵn sàng" and by_id[gid]["resting"] is False
    assert by_id[resting]["resting"] is True
    assert by_id[resting]["label"].startswith("hết lượt tuần tới ")
    assert listed["unusable"] == []
    assert "proxy" not in str(listed) and "hatch_sess" not in str(listed)


def test_a_video_from_a_prompt_comes_back_in_the_chat(
    bridge: Bridge,
    token_for: TokenFor,
) -> None:
    gid = add_muse_gmail(bridge.app, "a@gmail.com")
    photo = store(bridge.app, "ref.jpg")
    _, token = token_for(*MUSER)
    with McpTestClient(bridge.app, token) as mcp:
        started = mcp.data(
            "generate_video",
            {"prompt": "Cảnh A: cô gái mặc áo đỏ", "gmail_id": gid, "image_media_ids": [photo]},
        )
        job = _job(bridge, started["message_id"])
        bridge.fake.finish(job.runner_job_id, VIDEO)
        worker_of(bridge.app).track_now()
        waited = mcp.data(
            "wait_for_messages",
            {
                "conversation_id": started["conversation_id"],
                "after_id": started["message_id"],
                "timeout_sec": 5,
            },
        )
        conversations = mcp.data("list_conversations")
        [incoming] = waited["messages"]
        link = mcp.data("get_download_link", {"media_id": incoming["media_ids"][0]})

    assert started["gmail"]["email"] == "a@gmail.com"
    assert started["ratio"] == "9:16"
    assert started["status"] == "sending"
    assert conversations["conversations"][0]["title"] == "Claude · Cảnh A: cô gái mặc áo đỏ"
    assert bridge.fake.submitted()[0]["account_id"] == f"gmail-{gid}"
    assert incoming["direction"] == "in"
    assert incoming["text"] == "Video Muse · 10 giây · a@gmail.com"
    assert link["name"].endswith(".mp4")


def test_a_quota_error_then_another_gmail_and_send_again(
    bridge: Bridge,
    token_for: TokenFor,
) -> None:
    first = add_muse_gmail(bridge.app, "a@gmail.com")
    second = add_muse_gmail(bridge.app, "b@gmail.com")
    _, token = token_for(*MUSER)
    until = (clock.now() + timedelta(days=6)).timestamp()
    with McpTestClient(bridge.app, token) as mcp:
        started = mcp.data("generate_video", {"prompt": "Cảnh B", "gmail_id": first})
        cid, mid = started["conversation_id"], started["message_id"]
        job = _job(bridge, mid)
        bridge.fake.fail(job.runner_job_id, "quota", until=until, reason="limit tuần", msg="x")
        worker_of(bridge.app).track_now()
        failed = mcp.data(
            "wait_for_messages", {"conversation_id": cid, "after_id": mid, "timeout_sec": 5}
        )
        switched = mcp.data(
            "set_conversation_muse", {"conversation_id": cid, "gmail_id": second, "ratio": "16:9"}
        )
        again = mcp.data("retry_message", {"message_id": mid})
        retried = _job(bridge, mid, after=job.id)
        not_failed = mcp.call("retry_message", {"message_id": mid})

    [update] = failed["updated"]
    assert update["status"] == "failed"
    assert update["error"].startswith("a@gmail.com đã hết lượt video tuần này, dùng lại từ ")
    assert switched["gmail"]["email"] == "b@gmail.com" and switched["ratio"] == "16:9"
    assert again["status"] == "sending"
    assert retried.gmail_account_id == second
    assert bridge.fake.submitted()[-1]["account_id"] == f"gmail-{second}"
    assert not_failed.is_error and "Không gửi lại được tin này" in error_text(not_failed)


def test_bad_settings_and_foreign_conversations(
    bridge: Bridge,
    token_for: TokenFor,
) -> None:
    gid = add_muse_gmail(bridge.app)
    _, token = token_for(*MUSER)
    with McpTestClient(bridge.app, token) as mcp:
        cid = mcp.data("create_conversation")["id"]
        bad_ratio = mcp.call(
            "set_conversation_muse", {"conversation_id": cid, "gmail_id": gid, "ratio": "4:3"}
        )
        foreign = mcp.call("set_conversation_muse", {"conversation_id": 999, "gmail_id": gid})
    assert "Khung chỉ nhận 9:16, 16:9, 1:1." in error_text(bad_ratio)
    assert "Không tìm thấy hội thoại" in error_text(foreign)


def test_without_a_tool_muse_token_nothing_goes_to_muse(app: FastAPI, token_for: TokenFor) -> None:
    gid = add_muse_gmail(app)
    _, token = token_for(*MUSER)
    with McpTestClient(app, token) as mcp:
        listed = mcp.data("list_muse_gmails")
        refused = mcp.call("generate_video", {"prompt": "x", "gmail_id": gid})
    assert listed["configured"] is False
    assert "Chưa cấu hình tool-muse" in error_text(refused)


def test_muse_tools_need_muse_use(app: FastAPI, token_for: TokenFor) -> None:
    _, token = token_for("chat.use", "media.view")
    with McpTestClient(app, token) as mcp:
        tools = mcp.tools()
    muse = {"list_muse_gmails", "set_conversation_muse", "generate_video", "retry_message"}
    assert not muse & set(tools)


def test_set_conversation_muse_takes_a_kind_and_keeps_it_when_not_given(
    bridge: Bridge,
    token_for: TokenFor,
) -> None:
    gid = add_muse_gmail(bridge.app)
    _, token = token_for(*MUSER)
    with McpTestClient(bridge.app, token) as mcp:
        cid = mcp.data("create_conversation")["id"]
        image = mcp.data(
            "set_conversation_muse", {"conversation_id": cid, "gmail_id": gid, "kind": "image"}
        )
        kept = mcp.data("set_conversation_muse", {"conversation_id": cid, "gmail_id": gid})
        bad = mcp.call(
            "set_conversation_muse", {"conversation_id": cid, "gmail_id": gid, "kind": "gif"}
        )
    assert image["kind"] == "image" and kept["kind"] == "image"
    assert "Loại chỉ nhận Video hoặc Ảnh" in error_text(bad)


def test_generate_video_makes_a_video_even_in_an_image_conversation(
    bridge: Bridge,
    token_for: TokenFor,
) -> None:
    gid = add_muse_gmail(bridge.app)
    _, token = token_for(*MUSER)
    with McpTestClient(bridge.app, token) as mcp:
        cid = mcp.data("create_conversation")["id"]
        mcp.data(
            "set_conversation_muse", {"conversation_id": cid, "gmail_id": gid, "kind": "image"}
        )
        started = mcp.data(
            "generate_video", {"prompt": "Cảnh C", "gmail_id": gid, "conversation_id": cid}
        )
        _job(bridge, started["message_id"])
    assert started["kind"] == "video"
    assert bridge.fake.submitted()[-1]["kind"] == "video"
