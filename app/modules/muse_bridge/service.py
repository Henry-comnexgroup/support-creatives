"""muse-bridge: which Gmail a conversation sends to Muse with (B6), sending and tracking (B7-B9)."""

from dataclasses import dataclass
from datetime import datetime

from fastapi import FastAPI
from sqlalchemy.orm import Session

from app.crypto import Cipher
from app.modules.chat import service as chat_service
from app.modules.identity import clock
from app.modules.muse_bridge.models import RATIOS, MuseConversation
from app.modules.muse_login import service as muse_login
from app.modules.muse_login.errors import NotEligible
from app.web.render import LOCAL_TZ

STATE_WORDS = {
    "live": "sẵn sàng",
    "none": "chưa có cookie",
    "expired": "cookie hết hạn",
}


class SettingsError(ValueError):
    """The picked Gmail or ratio cannot be used; the text says why (422)."""


@dataclass(frozen=True, slots=True)
class Choice:
    """One Gmail in the picker: its muse-login view and how the picker words its state."""

    account: muse_login.MuseAccount
    label: str
    resting: bool


def configured(app: FastAPI) -> bool:
    """No token, no Muse: the picker says so and no conversation sends anywhere."""
    return bool(app.state.settings.tool_muse_token)


def settings_of(db: Session, conversation_id: int) -> MuseConversation | None:
    return db.get(MuseConversation, conversation_id)


def applies(db: Session, conversation_id: int) -> bool:
    """Chat's `applies` (C1): only conversations a Gmail was picked for go to Muse."""
    row = settings_of(db, conversation_id)
    return row is not None and row.gmail_account_id is not None


def resting_label(account: muse_login.MuseAccount, now: datetime) -> str | None:
    """ "hết lượt tuần tới 01/01 08:00" / "hết lượt tới 14:30 25/12" while the block lasts."""
    until = account.blocked_until
    if until is None or until <= now:
        return None
    local = until.astimezone(LOCAL_TZ)
    if account.block_kind == "week":
        return f"hết lượt tuần tới {local.strftime('%d/%m %H:%M')}"
    return f"hết lượt tới {local.strftime('%H:%M %d/%m')}"


def choice(account: muse_login.MuseAccount, now: datetime) -> Choice:
    resting = resting_label(account, now)
    if muse_login.login_running(account.gmail_id):
        label = "đang đăng nhập…"
    elif resting:
        label = resting
    elif account.state == "login_failed":
        label = (
            account.state_label[:1].lower() + account.state_label[1:]
        )  # "đăng nhập lỗi: <lý do>"
    else:
        label = STATE_WORDS.get(account.state, account.state_label)
    return Choice(account, label, resting is not None)


def choices(db: Session, cipher: Cipher) -> list[Choice]:
    now = clock.now()
    return [choice(account, now) for account in muse_login.eligible_accounts(db, cipher)]


def save_settings(
    app: FastAPI, db: Session, user_id: int, conversation_id: int, gmail_id: int | None, ratio: str
) -> MuseConversation:
    """Store the conversation's Gmail and ratio. A Gmail without a live cookie starts logging in
    in the background (the user approved this on 2026-12-25), unless it is already doing so."""
    chat_service.owned_conversation(db, user_id, conversation_id)
    if ratio not in RATIOS:
        raise SettingsError("Khung chỉ nhận " + ", ".join(RATIOS) + ".")
    account = None
    if gmail_id is not None:
        try:
            account = muse_login.muse_account(db, app.state.cipher, gmail_id)
        except NotEligible as error:
            raise SettingsError(f"Gmail này không dùng được cho Muse: {error}") from None
    row = settings_of(db, conversation_id) or MuseConversation(conversation_id=conversation_id)
    row.gmail_account_id, row.ratio = gmail_id, ratio
    db.add(row)
    db.commit()
    if account is not None and account.state != "live":
        muse_login.start_login(app, account.gmail_id)
    return row


def picked(db: Session, cipher: Cipher, row: MuseConversation | None) -> tuple[Choice | None, str]:
    """The conversation's Gmail as a Choice, or a warning when it can no longer be used."""
    if row is None or row.gmail_account_id is None:
        return None, ""
    try:
        account = muse_login.muse_account(db, cipher, row.gmail_account_id)
    except NotEligible as error:
        return None, f"Gmail đã chọn không còn dùng được cho Muse: {error}"
    return choice(account, clock.now()), ""
