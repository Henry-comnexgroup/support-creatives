import pytest
from fastapi import FastAPI
from sqlalchemy.orm import Session

from app.config import Settings
from app.modules.chat.models import Conversation, Message
from app.modules.media.models import MediaItem
from app.tools import chat_demo
from tests.integration.chat.conftest import member


def test_each_run_adds_a_sample_conversation_with_both_sides_images_and_videos(
    app: FastAPI, db: Session, settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    owner = member(app, "Nguoi.Dung@Example.com")
    someone_else = member(app)

    assert chat_demo.main(["--email", "nguoi.dung@example.com"], settings=settings) == 0
    assert chat_demo.main(["--email", " NGUOI.DUNG@example.com "], settings=settings) == 0

    titles = [
        c.title
        for c in db.query(Conversation).filter_by(owner_id=owner.id).order_by(Conversation.id)
    ]
    assert titles == ["Hội thoại mẫu", "Hội thoại mẫu 2"]
    assert db.query(Conversation).filter_by(owner_id=someone_else.id).count() == 0
    first = db.query(Conversation).filter_by(owner_id=owner.id).order_by(Conversation.id).first()
    assert first is not None
    messages = db.query(Message).filter_by(conversation_id=first.id).all()
    received_kinds = {
        db.get(MediaItem, link.media_id).kind  # type: ignore[union-attr]
        for message in messages
        if message.direction == "in"
        for link in message.media_links
    }
    assert {m.direction for m in messages} == {"in", "out"}
    assert received_kinds == {"image", "video"}
    assert len({m.created_at.date() for m in messages}) == 2  # over two days: time marks show
    assert first.last_preview.startswith("Chào bạn, Astro đây.")
    assert db.query(MediaItem).filter_by(source="demo").count() == 5  # the second run reuses them
    assert "Đã tạo «Hội thoại mẫu 2»" in capsys.readouterr().out


def test_an_unknown_email_stops_with_a_message(
    settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    assert chat_demo.main(["--email", "khong-co@example.com"], settings=settings) == 1
    assert "Không tìm thấy tài khoản: khong-co@example.com" in capsys.readouterr().err
