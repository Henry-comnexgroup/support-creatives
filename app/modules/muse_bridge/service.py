"""muse-bridge: which Gmail a conversation sends to Muse with (B6), sending and tracking (B7-B9)."""

import logging
from dataclasses import dataclass
from datetime import datetime

from fastapi import FastAPI
from sqlalchemy.orm import Session

from app.crypto import Cipher
from app.modules.browser_runtime.launcher import LaunchError
from app.modules.browser_runtime.runtime import ProfileClosed, ProfileNotRunning
from app.modules.chat import service as chat_service
from app.modules.chat.models import Message
from app.modules.identity import clock
from app.modules.media import service as media_service
from app.modules.muse_bridge import errors, payload
from app.modules.muse_bridge.client import AccountRestingError, ToolMuseClient, ToolMuseError
from app.modules.muse_bridge.models import MAX_ERROR, RATIOS, MuseConversation, MuseJob
from app.modules.muse_login import service as muse_login
from app.modules.muse_login.errors import LoginFailed, NotEligible
from app.web.render import LOCAL_TZ

logger = logging.getLogger(__name__)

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


# ---------- sending (B7) ----------

ACCOUNT_PREFIX = "gmail-"  # tool-muse's account id for a Gmail: "gmail-<id>"


class Stage:
    """Writes the note under the message while it is being sent (chat C2)."""

    def __init__(self, app: FastAPI, message_id: int) -> None:
        self.app, self.message_id = app, message_id

    def __call__(self, text: str) -> None:
        with self.app.state.sessionmaker() as db:
            message = db.get(Message, self.message_id)
            if message is not None and message.status == "sending":
                chat_service.set_delivery(db, self.message_id, "sending", note=text)


def _new_job(db: Session, message_id: int, gmail_id: int | None) -> MuseJob:
    job = MuseJob(message_id=message_id, gmail_account_id=gmail_id, status="preparing")
    db.add(job)
    db.commit()
    return job


def fail(app: FastAPI, job_id: int, failure: errors.Failure) -> None:
    """The job failed: show the sentence under the message; record logout / quota on the Gmail."""
    with app.state.sessionmaker() as db:
        job = db.get(MuseJob, job_id)
        if job is None:
            return
        job.status, job.error_kind, job.error = "failed", failure.kind, failure.text[:MAX_ERROR]
        db.commit()
        if failure.kind == "logout" and job.gmail_account_id is not None:
            muse_login.mark_expired(db, job.gmail_account_id, failure.text)
        if failure.block_kind and failure.until and job.gmail_account_id is not None:
            muse_login.set_blocked(
                db, job.gmail_account_id, failure.until, failure.block_kind, failure.muse_message
            )
        message = db.get(Message, job.message_id)
        if message is not None and message.status in ("sending", "saved"):
            chat_service.set_delivery(db, job.message_id, "failed", error=failure.text)


def _other(text: str) -> errors.Failure:
    return errors.Failure("other", text[:MAX_ERROR])


def _login(app: FastAPI, gmail_id: int, stage: Stage) -> list[dict]:
    try:
        return muse_login.ensure_cookies(app, gmail_id, on_stage=stage)
    except (
        LoginFailed,
        NotEligible,
        LaunchError,
        ProfileClosed,
        ProfileNotRunning,
        TimeoutError,
    ) as error:
        raise _StopError(_other(f"Đăng nhập Muse lỗi: {error or type(error).__name__}")) from None


class _StopError(Exception):
    """Ends a send early with the failure to show."""

    def __init__(self, failure: errors.Failure) -> None:
        super().__init__(failure.text)
        self.failure = failure


def send(app: FastAPI, message_id: int, client: ToolMuseClient) -> None:
    """Steps 4.1-4.6 of SPEC-muse-bridge.md for one outgoing message ("sending"). Runs in the
    bridge's sender thread; never raises (every failure lands under the message)."""
    with app.state.sessionmaker() as db:
        message = db.get(Message, message_id)
        if message is None or message.direction != "out" or message.status != "sending":
            return
        row = settings_of(db, message.conversation_id)
        gmail_id = row.gmail_account_id if row is not None else None
        ratio = row.ratio if row is not None else "9:16"
        job = _new_job(db, message_id, gmail_id)
        job_id = job.id
        items = media_service.get_items(db, [link.media_id for link in message.media_links])
        media = [items[link.media_id] for link in message.media_links if link.media_id in items]
        body = message.body
    try:
        if gmail_id is None:
            raise _StopError(_other("Hội thoại chưa chọn Gmail Muse."))
        try:
            content = payload.check(body, media)
        except payload.PayloadError as error:
            raise _StopError(_other(str(error))) from None
        with app.state.sessionmaker() as db:
            try:
                account = muse_login.muse_account(db, app.state.cipher, gmail_id)
            except NotEligible as error:
                raise _StopError(_other(f"Gmail này không dùng được cho Muse: {error}")) from None
            paths = [
                media_service.open_original(app.state.settings, item)[0] for item in content.images
            ]
        if account.blocked_until is not None and account.blocked_until > clock.now():
            raise _StopError(
                errors.blocked(account.block_kind, account.email, account.blocked_until)
            )
        try:
            health = client.health()
        except ToolMuseError as error:
            raise _StopError(_other(str(error))) from None
        if not health.get("museOk"):
            raise _StopError(_other("tool-muse chưa nạp được engine Muse."))
        stage = Stage(app, message_id)
        account_id = f"{ACCOUNT_PREFIX}{gmail_id}"
        cookies = _login(app, gmail_id, stage)
        try:
            client.put_account(account_id, account.email, cookies, account.proxy_url)
            if client.account(account_id).get("status") == "die":  # step 4.5: log in again, once
                with app.state.sessionmaker() as db:
                    muse_login.mark_expired(
                        db, gmail_id, "tool-muse báo Muse đã đăng xuất nick này"
                    )
                cookies = _login(app, gmail_id, stage)
                client.put_account(account_id, account.email, cookies, account.proxy_url)
            images = [
                payload.data_url(path, item)
                for path, item in zip(paths, content.images, strict=True)
            ]
            runner_id = client.submit(
                account_id,
                content.prompt,
                images,
                duration=payload.DURATION,
                ratio=ratio,
                ref=f"msg-{message_id}",
            )
        except AccountRestingError as error:
            raise _StopError(errors.classify(error.info, account.email)) from None
        except ToolMuseError as error:
            raise _StopError(_other(str(error))) from None
    except _StopError as stop:
        fail(app, job_id, stop.failure)
        return
    except Exception:  # anything unforeseen still ends under the message, never in a dead thread
        logger.exception("Gửi tin %s sang tool-muse bị lỗi", message_id)
        fail(app, job_id, _other("Lỗi khi gửi sang tool-muse; xem log của app."))
        return
    with app.state.sessionmaker() as db:
        job = db.get(MuseJob, job_id)
        if job is not None:
            job.runner_job_id, job.status = runner_id, "queued"
            db.commit()
        chat_service.set_delivery(db, message_id, "sending", note="Đã gửi tool-muse")
