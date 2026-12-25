import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.chat import service
from app.modules.chat.models import Conversation, Message
from app.modules.chat.service import create_conversation
from app.modules.identity import clock
from app.modules.identity.models import User
from tests.integration.chat.conftest import member

START = datetime(2026, 12, 25, 1, 0, tzinfo=UTC)
MESSAGE = re.compile(r'<div class="chat-sep"><span>([^<]+)</span></div>|id="msg-(\d+)"')


def shown(html: str) -> list[str | int]:
    """Time marks (str) and message ids (int) in screen order."""
    return [mark or int(n) for mark, n in MESSAGE.findall(html)]


def ids(html: str) -> list[int]:
    return [x for x in shown(html) if isinstance(x, int)]


@pytest.fixture
def chat(
    app: FastAPI, client_as: Callable[[User], TestClient], db: Session
) -> tuple[User, TestClient, Conversation]:
    user = member(app)
    return user, client_as(user), create_conversation(db, user.id)


def fill(
    db: Session, conversation: Conversation, count: int, gaps: dict[int, int] | None = None
) -> list[Message]:
    """`count` messages a minute apart (plus extra minutes before the indexes in `gaps`)."""
    messages, minutes = [], 0
    for n in range(count):
        minutes += 1 + (gaps or {}).get(n, 0)
        message = Message(
            conversation_id=conversation.id,
            direction="out" if n % 3 else "in",
            body=f"tin {n}",
            status="saved" if n % 3 else None,
            created_at=START + timedelta(minutes=minutes),
        )
        db.add(message)
        messages.append(message)
    db.commit()
    return messages


def test_scrolling_up_walks_back_fifty_at_a_time_without_gaps_or_repeats(
    chat: tuple[User, TestClient, Conversation], db: Session
) -> None:
    _, client, conversation = chat
    messages = fill(db, conversation, 200)

    page = client.get(f"/chat/{conversation.id}").text
    seen = ids(page)
    assert 'data-has-older="true"' in page
    more = "1"
    while more == "1":
        response = client.get(f"/chat/{conversation.id}/messages?before={seen[0]}")
        more = response.headers["X-Has-More"]
        seen = ids(response.text) + seen

    assert seen == [m.id for m in messages]
    assert len(ids(page)) == 50


def test_a_short_conversation_has_nothing_older(
    chat: tuple[User, TestClient, Conversation], db: Session
) -> None:
    _, client, conversation = chat
    messages = fill(db, conversation, 3)

    page = client.get(f"/chat/{conversation.id}").text
    older = client.get(f"/chat/{conversation.id}/messages?before={messages[0].id}")

    assert 'data-has-older="false"' in page
    assert ids(older.text) == [] and older.headers["X-Has-More"] == "0"


def test_time_marks_neither_repeat_nor_vanish_where_two_pages_meet(
    chat: tuple[User, TestClient, Conversation], db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, client, conversation = chat
    # pauses of 20 minutes before message 0, 30, 49, 50 and 120: marks fall on and around the seam
    messages = fill(db, conversation, 130, gaps={30: 20, 49: 20, 50: 20, 120: 20})
    monkeypatch.setattr(clock, "now", lambda: START + timedelta(days=1))
    everything = service.timeline(db, messages, None)
    expected = [
        x
        for item in everything
        for x in ([item.separator] if item.separator else []) + [item.message.id]
    ]

    page = shown(client.get(f"/chat/{conversation.id}").text)
    while True:
        first = next(x for x in page if isinstance(x, int))
        older = client.get(f"/chat/{conversation.id}/messages?before={first}")
        if not ids(older.text):
            break
        page = shown(older.text) + page

    assert page == expected


def test_new_messages_are_those_written_after_the_last_one_shown(
    chat: tuple[User, TestClient, Conversation], db: Session
) -> None:
    _, client, conversation = chat
    shown_before = fill(db, conversation, 3)
    late = Message(  # arrives now but carries the other side's earlier time
        conversation_id=conversation.id, direction="in", body="đến trễ", created_at=START
    )
    db.add(late)
    db.commit()

    response = client.get(f"/chat/{conversation.id}/messages?after={shown_before[-1].id}")

    assert ids(response.text) == [late.id]
    assert ids(client.get(f"/chat/{conversation.id}/messages?after={late.id}").text) == []


def test_paging_asks_for_exactly_one_direction(
    chat: tuple[User, TestClient, Conversation], db: Session
) -> None:
    _, client, conversation = chat
    message = fill(db, conversation, 1)[0]

    assert client.get(f"/chat/{conversation.id}/messages").status_code == 422
    url = f"/chat/{conversation.id}/messages?before={message.id}&after={message.id}"
    assert client.get(url).status_code == 422


def test_paging_stays_inside_my_own_conversation(
    chat: tuple[User, TestClient, Conversation], app: FastAPI, db: Session
) -> None:
    user, client, conversation = chat
    other = create_conversation(db, user.id)
    foreign = create_conversation(db, member(app).id)
    elsewhere = fill(db, other, 1)[0]

    assert client.get(f"/chat/{conversation.id}/messages?before={elsewhere.id}").status_code == 404
    assert client.get(f"/chat/{foreign.id}/messages?after=0").status_code == 404
