"""muse-bridge B1: tables follow conversation, message and Gmail; 0013 downgrades safely."""

from pathlib import Path

from fastapi import FastAPI
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db import make_engine
from app.migrate import downgrade, upgrade
from app.modules.chat import service as chat_service
from app.modules.gmail_accounts import service as gmail_service
from app.modules.identity.models import Role
from app.modules.muse_bridge.models import MuseConversation, MuseJob
from tests.integration.chat.conftest import add_conversation, add_message, member
from tests.integration.profiles.conftest import add_gmail
from tests.integration.test_migrations import _file_in_a_message, sqlite_url


def test_defaults(app: FastAPI, db: Session) -> None:
    conversation = add_conversation(db, member(app))
    message = add_message(db, conversation)
    db.add_all([MuseConversation(conversation_id=conversation.id), MuseJob(message_id=message.id)])
    db.commit()

    settings = db.get(MuseConversation, conversation.id)
    job = db.scalars(select(MuseJob)).one()

    assert settings is not None and (settings.gmail_account_id, settings.ratio) == (None, "9:16")
    assert (job.status, job.error_kind, job.error, job.runner_job_id) == ("preparing", "", "", None)
    assert message.delivery_note is None


def test_deleting_the_conversation_keeps_its_jobs_for_cleanup(app: FastAPI, db: Session) -> None:
    owner = member(app)
    conversation = add_conversation(db, owner)
    message = add_message(db, conversation)
    db.add_all([MuseConversation(conversation_id=conversation.id), MuseJob(message_id=message.id)])
    db.commit()

    chat_service.delete_conversation(db, owner.id, conversation.id)
    db.expire_all()

    assert db.scalars(select(MuseConversation)).all() == []
    assert (
        db.scalars(select(MuseJob)).one().message_id is None
    )  # the worker cleans tool-muse, then the row


def test_deleting_the_gmail_keeps_the_rows_without_it(app: FastAPI, db: Session) -> None:
    account = add_gmail(db)
    conversation = add_conversation(db, member(app))
    message = add_message(db, conversation)
    db.add_all(
        [
            MuseConversation(conversation_id=conversation.id, gmail_account_id=account.id),
            MuseJob(message_id=message.id, gmail_account_id=account.id),
        ]
    )
    db.commit()

    gmail_service.delete_account(db, account)
    db.expire_all()

    assert db.get(MuseConversation, conversation.id).gmail_account_id is None
    assert db.scalars(select(MuseJob)).one().gmail_account_id is None


def test_members_get_muse_use_by_default(db: Session) -> None:
    role = db.scalars(select(Role).where(Role.key == "member")).one()

    assert "muse.use" in {perm.key for perm in role.permissions}


def test_0013_downgrades_without_touching_message_files(tmp_path: Path) -> None:
    """Dropping delivery_note must not rebuild chat_messages: CASCADE would empty file links."""
    url = sqlite_url(tmp_path / "m.db")
    engine = make_engine(url)  # foreign keys on, as on the bench
    upgrade(url, "0012")
    with engine.begin() as conn:
        _file_in_a_message(conn)
    upgrade(url)
    with engine.begin() as conn:
        conn.execute(text("UPDATE chat_messages SET delivery_note = 'Đang render'"))

    downgrade(url, "0012")
    with engine.connect() as conn:
        links = conn.execute(text("SELECT count(*) FROM chat_message_media")).scalar_one()
        columns = {row[1] for row in conn.execute(text("PRAGMA table_info(chat_messages)"))}
        violations = conn.execute(text("PRAGMA foreign_key_check")).all()
    engine.dispose()

    assert links == 1 and violations == []
    assert "delivery_note" not in columns
