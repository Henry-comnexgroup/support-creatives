"""Make a sample conversation to look at the chat screen (until the send/receive module exists).

    docker compose exec app python -m app.tools.chat_demo --email <email>
    uv run python -m app.tools.chat_demo --email <email>

Each run adds a new conversation ("Hội thoại mẫu", then "Hội thoại mẫu 2"...) for that user, with
sent and received messages over two days and the images and videos in chat_demo_assets/.
Nothing else is touched.
"""

import argparse
import sys
from datetime import timedelta
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.db import make_engine, make_sessionmaker
from app.modules.chat import service
from app.modules.chat.models import Message, MessageMedia
from app.modules.chat.naming import numbered, title_key
from app.modules.identity import clock
from app.modules.identity.models import User
from app.modules.media.service import store_file

ASSETS = Path(__file__).resolve().parent / "chat_demo_assets"
TITLE = "Hội thoại mẫu"

# (minutes before now, side, text, files)
SCRIPT: tuple[tuple[int, str, str, tuple[str, ...]], ...] = (
    (1560, "out", "Mình cần video sản phẩm áo beige seamless, góc sau lưng.", ()),
    (
        1557,
        "in",
        "Ok, trước khi quay mình gửi 2 ảnh mặt trước và mặt sau để bạn duyệt màu nhé.",
        ("ao-mat-truoc.jpg", "ao-mat-sau.jpg"),
    ),
    (1500, "out", "Màu ổn rồi. Làm video quay lưng giúp mình.", ()),
    (1490, "in", "Đây là bản video đầu, 6 giây.", ("video-lung.mp4",)),
    (50, "out", "Sau lưng chữ V khoét sâu đến gần khuy cài mà, xem lại ảnh đi", ()),
    (
        48,
        "in",
        "Sửa xong rồi nhé — bản bếp sáng này đúng 4 hàng khuy x 3 cột, tab khuy kết thúc sát mép "
        "dưới áo, không còn vải dưới hàng khuy cuối. Kèm hoạ tiết vải để bạn so.",
        ("video-lung.webm", "hoa-tiet.jpg"),
    ),
    (46, "out", "", ("ao-mat-sau.jpg",)),
    (45, "out", "Chỗ này dây vai còn hẹp, sửa thêm nhé.", ()),
    (5, "out", "hello muse", ()),
    (
        4,
        "in",
        "Chào bạn, Astro đây. Hôm nay bạn muốn làm tiếp video sản phẩm, hay có việc gì khác "
        "giao mình không?",
        (),
    ),
)


def _files(db: Session, settings: Settings, owner: User) -> dict[str, int]:
    names = {name for *_, files in SCRIPT for name in files}
    ids = {}
    for name in sorted(names):
        with (ASSETS / name).open("rb") as stream:
            ids[name] = store_file(db, settings, stream, name, "demo", owner.id).item.id
    return ids


def make_demo(db: Session, settings: Settings, owner: User) -> tuple[int, str]:
    """Add one sample conversation for `owner`; returns its id and title."""
    taken = {title_key(c.title) for c in service.list_conversations(db, owner.id)}
    conversation = service.create_conversation(db, owner.id, numbered(TITLE, taken))
    files = _files(db, settings, owner)
    now = clock.now()
    for minutes, side, text, names in SCRIPT:
        when = now - timedelta(minutes=minutes)
        media_ids = [files[name] for name in names]
        if side == "in":
            service.add_incoming(db, conversation.id, text, media_ids, created_at=when)
            continue
        db.add(
            Message(
                conversation_id=conversation.id,
                direction="out",
                body=text,
                status="saved",
                sender_user_id=owner.id,
                created_at=when,
                media_links=[
                    MessageMedia(position=n, media_id=media_id)
                    for n, media_id in enumerate(media_ids)
                ],
            )
        )
        db.commit()
    *_, (minutes, _, text, names) = SCRIPT
    conversation.last_message_at = now - timedelta(minutes=minutes)
    conversation.last_preview = text
    db.commit()
    return conversation.id, conversation.title


def main(argv: list[str] | None = None, *, settings: Settings | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--email", required=True, help="the account that gets the conversation")
    args = parser.parse_args(argv)
    settings = settings or get_settings()
    email = args.email.strip().lower()

    engine = make_engine(settings.database_url)
    try:
        with make_sessionmaker(engine)() as db:
            owner = db.scalar(select(User).where(func.lower(User.email) == email))
            if owner is None:
                print(f"Không tìm thấy tài khoản: {email}", file=sys.stderr)
                return 1
            conversation_id, title = make_demo(db, settings, owner)
    finally:
        engine.dispose()
    print(f"Đã tạo «{title}» cho {email}: /chat/{conversation_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
