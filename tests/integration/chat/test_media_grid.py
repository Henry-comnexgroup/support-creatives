import re
from collections.abc import Callable

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.chat.models import Message, MessageMedia
from app.modules.chat.service import create_conversation, send_message
from app.modules.identity.models import User
from tests.integration.chat.conftest import member
from tests.integration.media.conftest import add_item

OpenClient = Callable[..., TestClient]


def ready(db: Session, name: str, **values: object) -> int:
    defaults = {"thumb_status": "ready", "thumb_format": "webp", "width": 640, "height": 480}
    return add_item(db, name, **(defaults | values)).id


def files_class(html: str, message_id: int) -> str:
    block = html.split(f'id="msg-{message_id}"', 1)[1]
    found = re.search(r'class="msg-files (\w+)"', block)
    assert found is not None
    return found.group(1)


def test_one_three_and_seven_files_get_their_layouts(
    app: FastAPI, client_as: Callable[[User], TestClient], db: Session
) -> None:
    owner = member(app)
    conversation = create_conversation(db, owner.id)
    single = send_message(
        db, owner.id, conversation.id, "", [ready(db, "doc.jpg", width=1080, height=1920)]
    )
    three = send_message(
        db, owner.id, conversation.id, "", [ready(db, f"b{n}.jpg") for n in range(3)]
    )
    seven = send_message(
        db, owner.id, conversation.id, "", [ready(db, f"c{n}.jpg") for n in range(7)]
    )

    html = client_as(owner).get(f"/chat/{conversation.id}").text

    assert files_class(html, single.id) == "one"
    assert "width: 158px; aspect-ratio: 1080 / 1920" in html  # 280 px tall, ratio kept
    assert files_class(html, three.id) == "grid2"
    assert files_class(html, seven.id) == "grid3"
    assert f'data-entry-key="{seven.id}-6"' in html
    assert 'data-entries-url="/chat/' in html and 'data-viewer-actions="chat"' in html
    assert 'id="media-viewer-template"' in html


def test_a_video_shows_its_duration_and_a_download_on_hover(
    app: FastAPI, client_as: Callable[[User], TestClient], db: Session
) -> None:
    owner = member(app)
    conversation = create_conversation(db, owner.id)
    clip = ready(db, "lưng.mp4", kind="video", format="mp4", mime="video/mp4", duration_ms=10_400)
    send_message(db, owner.id, conversation.id, "đây", [clip])

    html = client_as(owner).get(f"/chat/{conversation.id}").text

    assert '<span class="mt-dur">0:10</span>' in html
    assert f'href="/media/{clip}/download" download' in html


def test_the_viewer_list_walks_every_file_of_both_sides_in_order(
    app: FastAPI, client_as: Callable[[User], TestClient], db: Session
) -> None:
    owner = member(app)
    conversation = create_conversation(db, owner.id)
    a, b, c = ready(db, "a.jpg"), ready(db, "b.jpg"), ready(db, "c.jpg")
    first = send_message(db, owner.id, conversation.id, "", [a, b])
    reply = Message(conversation_id=conversation.id, direction="in", body="bản sửa")
    reply.media_links = [MessageMedia(position=0, media_id=c)]
    db.add(reply)
    db.commit()
    again = send_message(db, owner.id, conversation.id, "lại", [a])

    entries = client_as(owner).get(f"/chat/{conversation.id}/media").json()

    assert [(e["id"], e["key"]) for e in entries] == [
        (a, f"{first.id}-0"),
        (b, f"{first.id}-1"),
        (c, f"{reply.id}-0"),
        (a, f"{again.id}-0"),
    ]
    assert entries[2]["file_url"] == f"/media/{c}/file"


def test_someone_elses_files_are_404(
    app: FastAPI, client_as: Callable[[User], TestClient], db: Session
) -> None:
    conversation = create_conversation(db, member(app).id)

    assert client_as(member(app)).get(f"/chat/{conversation.id}/media").status_code == 404


def test_without_media_view_the_files_are_named_not_shown(
    client_with: OpenClient, db: Session
) -> None:
    chatter = client_with("chat.use", "media.upload")
    conversation_id = int(
        chatter.post("/chat", follow_redirects=False).headers["location"].split("/")[-1]
    )
    chatter.post(f"/chat/{conversation_id}/messages", data={"media_ids": [str(ready(db, "a.jpg"))]})

    html = chatter.get(f"/chat/{conversation_id}").text

    assert "Không có quyền xem tệp" in html
    assert 'class="mt ' not in html


def test_image_tiles_offer_to_be_used_as_a_reference(
    app: FastAPI, client_as: Callable[[User], TestClient], db: Session
) -> None:
    """D36: an image in a message attaches to the composer in one click; a video does not."""
    owner = member(app)
    conversation = create_conversation(db, owner.id)
    photo = ready(db, "anh.jpg")
    clip = ready(db, "clip.mp4", kind="video", format="mp4", mime="video/mp4", duration_ms=4_000)
    send_message(db, owner.id, conversation.id, "", [photo, clip])

    html = client_as(owner).get(f"/chat/{conversation.id}").text

    assert html.count("data-media-reuse") == 1
    reuse = html.split("data-media-reuse", 1)[1].split(">", 1)[0]
    assert f'"id": {photo}' in reuse.replace("&#34;", '"')
    assert 'aria-label="Dùng làm ảnh tham chiếu: anh.jpg"' in reuse


def test_without_media_upload_there_is_no_reuse_button(
    client_with: OpenClient, db: Session
) -> None:
    viewer = client_with("chat.use", "media.view")
    conversation_id = int(
        viewer.post("/chat", follow_redirects=False).headers["location"].split("/")[-1]
    )
    from app.modules.chat.models import Conversation

    owner_id = db.get(Conversation, conversation_id).owner_id
    send_message(db, owner_id, conversation_id, "", [ready(db, "a.jpg")])

    html = viewer.get(f"/chat/{conversation_id}").text

    assert 'class="mt ' in html and "data-media-reuse" not in html
