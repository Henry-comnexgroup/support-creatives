from fastapi import FastAPI
from sqlalchemy.orm import Session

from app.modules.chat.models import Conversation, Message
from app.modules.identity.models import User
from tests.conftest import create_user


def member(app: FastAPI, email: str | None = None) -> User:
    return create_user(app, email, roles=("member",))


def add_conversation(db: Session, owner: User, title: str = "Hội thoại 1") -> Conversation:
    conversation = Conversation(owner_id=owner.id, title=title, title_key=title.strip().lower())
    db.add(conversation)
    db.commit()
    return conversation


def add_message(
    db: Session, conversation: Conversation, body: str = "chào", **values: object
) -> Message:
    message = Message(
        **(
            {
                "conversation_id": conversation.id,
                "direction": "out",
                "body": body,
                "status": "saved",
            }
            | values
        )
    )
    db.add(message)
    db.commit()
    return message
