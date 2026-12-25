import re
from collections.abc import Callable

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.chat.models import Conversation
from app.modules.chat.service import create_conversation
from app.modules.identity.models import User
from tests.integration.chat.conftest import add_conversation, member

OpenClient = Callable[..., TestClient]


def chat_client(app: FastAPI, client_as: Callable[[User], TestClient]) -> tuple[User, TestClient]:
    user = member(app)
    return user, client_as(user)


def test_chat_without_conversations_offers_to_start_one(
    app: FastAPI, client_as: Callable[[User], TestClient]
) -> None:
    _, client = chat_client(app, client_as)

    html = client.get("/chat").text

    assert "Chưa có hội thoại nào" in html
    assert "Bắt đầu hội thoại" in html
    assert 'class="pg"' not in html  # the chat fills the content area
    assert "/static/js/chat.js" in html


def test_starting_a_conversation_opens_it_with_its_system_title(
    app: FastAPI, client_as: Callable[[User], TestClient], db: Session
) -> None:
    user, client = chat_client(app, client_as)

    response = client.post("/chat", follow_redirects=False)
    conversation = db.query(Conversation).filter_by(owner_id=user.id).one()
    page = client.get(response.headers["location"]).text

    assert response.status_code == 303
    assert response.headers["location"] == f"/chat/{conversation.id}"
    assert "<h1 data-chat-rename" in page
    assert "Hội thoại 1</h1>" in page
    assert 'aria-current="page"' in page


def test_chat_opens_the_conversation_with_the_latest_activity(
    app: FastAPI, client_as: Callable[[User], TestClient], db: Session
) -> None:
    user, client = chat_client(app, client_as)
    create_conversation(db, user.id)
    newest = create_conversation(db, user.id)

    response = client.get("/chat", follow_redirects=False)

    assert response.status_code == 303
    assert response.headers["location"] == f"/chat/{newest.id}"


def test_the_list_shows_only_my_conversations(
    app: FastAPI, client_as: Callable[[User], TestClient], db: Session
) -> None:
    user, client = chat_client(app, client_as)
    mine = create_conversation(db, user.id, "Đơn áo beige")
    theirs = create_conversation(db, member(app).id, "Của người khác")

    html = client.get(f"/chat/{mine.id}").text
    sidebar = client.get(f"/chat/_sidebar?current={mine.id}").text

    assert "Đơn áo beige" in html and "Của người khác" not in html
    assert f'href="/chat/{theirs.id}"' not in sidebar
    assert "<html" not in sidebar
    assert re.search(rf'href="/chat/{mine.id}" aria-current="page"', sidebar)


def test_someone_elses_conversation_is_404_everywhere(
    app: FastAPI, client_as: Callable[[User], TestClient], db: Session
) -> None:
    _, client = chat_client(app, client_as)
    theirs = create_conversation(db, member(app).id)

    assert client.get(f"/chat/{theirs.id}").status_code == 404
    assert client.post(f"/chat/{theirs.id}/title", data={"title": "Của tôi"}).status_code == 404
    assert client.get("/chat/999999").status_code == 404


def test_rename_answers_the_new_header_and_refreshes_the_list(
    app: FastAPI, client_as: Callable[[User], TestClient], db: Session
) -> None:
    user, client = chat_client(app, client_as)
    conversation = create_conversation(db, user.id)

    response = client.post(f"/chat/{conversation.id}/title", data={"title": "  Đơn áo beige "})

    db.refresh(conversation)
    assert response.status_code == 200
    assert "Đơn áo beige</h1>" in response.text
    assert response.headers["HX-Trigger"] == "chatConversationsChanged"
    assert conversation.title == "Đơn áo beige"


def test_a_taken_title_comes_back_with_the_message_and_what_was_typed(
    app: FastAPI, client_as: Callable[[User], TestClient], db: Session
) -> None:
    user, client = chat_client(app, client_as)
    create_conversation(db, user.id, "Đơn áo beige")
    second = create_conversation(db, user.id)

    response = client.post(f"/chat/{second.id}/title", data={"title": " đơn ÁO BEIGE "})

    db.refresh(second)
    assert response.status_code == 422
    assert "Bạn đã có hội thoại tên này" in response.text
    assert 'value=" đơn ÁO BEIGE "' in response.text
    assert 'aria-invalid="true"' in response.text
    assert "HX-Trigger" not in response.headers
    assert second.title == "Hội thoại 2"


def test_an_empty_or_long_title_is_refused(
    app: FastAPI, client_as: Callable[[User], TestClient], db: Session
) -> None:
    user, client = chat_client(app, client_as)
    conversation = create_conversation(db, user.id)

    empty = client.post(f"/chat/{conversation.id}/title", data={"title": "  "})
    long = client.post(f"/chat/{conversation.id}/title", data={"title": "x" * 101})

    assert empty.status_code == 422 and "không được để trống" in empty.text
    assert long.status_code == 422 and "tối đa 100 ký tự" in long.text


def test_chat_needs_chat_use(client_with: OpenClient) -> None:
    nobody = client_with()
    chatter = client_with("chat.use")

    assert nobody.get("/chat").status_code == 403
    assert nobody.post("/chat").status_code == 403
    assert 'href="/chat"' not in nobody.get("/").text
    assert 'href="/chat"' in chatter.get("/").text


def test_other_pages_keep_their_layout(client: TestClient) -> None:
    html = client.get("/media").text

    assert '<div class="scroll">' in html and '<div class="pg">' in html


def test_the_header_and_each_row_offer_to_delete(
    app: FastAPI, db: Session, client_as: Callable[[User], TestClient]
) -> None:
    user, client = chat_client(app, client_as)
    other = add_conversation(db, user, "Đơn khác")
    current = add_conversation(db, user, "Đơn đang mở")

    html = client.get(f"/chat/{current.id}").text

    assert f'action="/chat/{current.id}/delete" data-confirm="Xóa hội thoại “Đơn đang mở”?' in html
    assert f'<div class="chat-item" data-conversation-id="{other.id}">' in html
    assert f'action="/chat/{other.id}/delete"' in html
    assert f'name="current" value="{current.id}"' in html
    assert f'<a href="/chat/{current.id}" aria-current="page">' in html
