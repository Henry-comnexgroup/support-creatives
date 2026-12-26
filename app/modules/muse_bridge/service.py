"""muse-bridge: which Gmail a conversation sends to Muse with (B6), sending and tracking (B7-B9)."""

import logging
import tempfile
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from fastapi import FastAPI
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.crypto import Cipher
from app.modules.browser_runtime.launcher import LaunchError
from app.modules.browser_runtime.runtime import ProfileClosed, ProfileNotRunning
from app.modules.chat import service as chat_service
from app.modules.chat.models import Message
from app.modules.gmail_accounts import service as gmail_service
from app.modules.identity import clock
from app.modules.media import service as media_service
from app.modules.muse_bridge import errors, history, payload
from app.modules.muse_bridge.client import AccountRestingError, ToolMuseClient, ToolMuseError
from app.modules.muse_bridge.models import (
    KINDS,
    MAX_ERROR,
    RATIOS,
    MuseConversation,
    MuseJob,
    MuseKind,
)
from app.modules.muse_login import cookies as cookie_rules
from app.modules.muse_login import service as muse_login
from app.modules.muse_login.errors import HELD_TEXT, Checkpoint, LoginFailed, NotEligible
from app.modules.profiles import service as profiles
from app.modules.proxies import service as proxies
from app.modules.proxies.geoip import locale_for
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
    short: str = ""  # D36 (L3): the option's text; the whole label goes in its title

    @property
    def text(self) -> str:
        return self.short or self.label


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


def resting_short(account: muse_login.MuseAccount) -> str:
    """The short form of resting_label for the option text: "hết lượt tới 01/01" / "… tới 14:30"."""
    local = account.blocked_until.astimezone(LOCAL_TZ)
    return f"hết lượt tới {local.strftime('%d/%m' if account.block_kind == 'week' else '%H:%M')}"


def choice(account: muse_login.MuseAccount, now: datetime, running: bool | None = None) -> Choice:
    """running: whether the login was running when the caller asked, before reading the state (D39,
    L10); None asks now."""
    resting = resting_label(account, now)
    short = ""
    if muse_login.login_running(account.gmail_id) if running is None else running:
        # antidetect-audit F3: password logins take turns, so one may wait before it starts
        waiting = muse_login.login_waiting(account.gmail_id)
        label = "đang chờ lượt đăng nhập…" if waiting else "đang đăng nhập…"
    elif resting:
        label, short = resting, resting_short(account)
    elif account.state == "login_failed":
        label = (
            account.state_label[:1].lower() + account.state_label[1:]
        )  # "đăng nhập lỗi: <lý do>"
        short = label.split(":", 1)[0]
    else:
        label = STATE_WORDS.get(account.state, account.state_label)
    return Choice(account, label, resting is not None, short if short != label else "")


@dataclass(frozen=True, slots=True)
class Unusable:
    """A Gmail the picker shows greyed out, so the user sees why it cannot be picked."""

    gmail_id: int
    label: str  # "<email> — <reason>"


def unusable_label(item: muse_login.Unusable) -> str:
    prefix = f"Gmail {item.email} "  # some reasons start with the email the label already shows
    reason = item.reason.removeprefix(prefix)
    return f"{item.email} — {reason}"


def options(
    db: Session, cipher: Cipher, running: frozenset[int] = frozenset()
) -> tuple[list[Choice], list[Unusable]]:
    """The picker's Gmails: those usable for Muse with their state, then those held by a profile
    that miss a condition, with the reason (SPEC-muse-login 1: say which condition is missing).
    running: Gmails whose login the caller saw running before this read (D39, L10)."""
    now = clock.now()
    usable, unusable = muse_login.accounts_by_use(db, cipher)
    return (
        [choice(account, now, True if account.gmail_id in running else None) for account in usable],
        [Unusable(item.gmail_id, unusable_label(item)) for item in unusable],
    )


def save_settings(
    app: FastAPI,
    db: Session,
    user_id: int,
    conversation_id: int,
    gmail_id: int | None,
    ratio: str,
    kind: str | None = None,
) -> MuseConversation:
    """Store the conversation's Gmail, ratio and kind (D36; None keeps the stored kind). A Gmail
    without a live cookie starts logging in in the background (the user approved this on
    2026-12-25), unless it is already doing so."""
    chat_service.owned_conversation(db, user_id, conversation_id)
    if ratio not in RATIOS:
        raise SettingsError("Khung chỉ nhận " + ", ".join(RATIOS) + ".")
    if kind is not None and kind not in KINDS:
        raise SettingsError("Loại chỉ nhận Video hoặc Ảnh.")
    account = None
    if gmail_id is not None:
        try:
            account = muse_login.muse_account(db, app.state.cipher, gmail_id)
        except NotEligible as error:
            raise SettingsError(f"Gmail này không dùng được cho Muse: {error}") from None
    row = settings_of(db, conversation_id) or MuseConversation(conversation_id=conversation_id)
    row.gmail_account_id, row.ratio = gmail_id, ratio
    if kind is not None:
        row.kind = kind
    elif row.kind is None:
        row.kind = MuseKind.VIDEO
    db.add(row)
    db.commit()
    if account is not None and account.state != "live":
        muse_login.start_login(app, account.gmail_id)
    return row


def picked(
    db: Session, cipher: Cipher, row: MuseConversation | None, running: bool | None = None
) -> tuple[Choice | None, str]:
    """The conversation's Gmail as a Choice, or a warning when it can no longer be used. running:
    as in `choice`."""
    if row is None or row.gmail_account_id is None:
        return None, ""
    try:
        account = muse_login.muse_account(db, cipher, row.gmail_account_id)
    except NotEligible as error:
        return None, f"Gmail đã chọn không còn dùng được cho Muse: {error}"
    return choice(account, clock.now(), running), ""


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


def _new_job(db: Session, message_id: int, gmail_id: int | None, kind: str) -> MuseJob:
    job = MuseJob(message_id=message_id, gmail_account_id=gmail_id, status="preparing", kind=kind)
    db.add(job)
    db.commit()
    return job


def _others_left(db: Session, cipher: Cipher, gmail_id: int | None, kind: str) -> bool:
    """Is there another Gmail the user could pick for this send? For a video it must not be
    resting on a video quota; image quotas are not kept here, so any other usable Gmail counts."""
    now = clock.now()
    usable, _unusable = muse_login.accounts_by_use(db, cipher)
    return any(
        account.gmail_id != gmail_id
        and (
            kind == MuseKind.IMAGE or account.blocked_until is None or account.blocked_until <= now
        )
        for account in usable
    )


def fail(app: FastAPI, job_id: int, failure: errors.Failure) -> None:
    """The job failed: show the sentence under the message; record logout / quota on the Gmail."""
    with app.state.sessionmaker() as db:
        job = db.get(MuseJob, job_id)
        if job is None:
            return
        if failure.kind in ("quota_week", "quota_time", "checkpoint") and not _others_left(
            db, app.state.cipher, job.gmail_account_id, job.kind or MuseKind.VIDEO
        ):
            failure = errors.none_left(failure)
        job.status, job.error = "failed", failure.text[:MAX_ERROR]
        job.error_kind = failure.stored_kind
        db.commit()
        if failure.kind == "logout" and job.gmail_account_id is not None:
            muse_login.mark_expired(db, job.gmail_account_id, failure.text)
        if failure.kind == "checkpoint" and job.gmail_account_id is not None:  # D37
            muse_login.mark_checkpoint(db, job.gmail_account_id, failure.state_note or HELD_TEXT)
        if failure.block_kind and failure.until and job.gmail_account_id is not None:
            muse_login.set_blocked(
                db, job.gmail_account_id, failure.until, failure.block_kind, failure.muse_message
            )
        message = db.get(Message, job.message_id)
        if message is not None and message.status in ("sending", "saved"):
            chat_service.set_delivery(db, job.message_id, "failed", error=failure.text)


def _other(text: str) -> errors.Failure:
    return errors.Failure("other", text[:MAX_ERROR])


def _login(app: FastAPI, account: muse_login.MuseAccount, stage: Stage) -> list[dict]:
    try:
        return muse_login.ensure_cookies(app, account.gmail_id, on_stage=stage)
    except Checkpoint as error:  # D37: muse-login turned the Gmail "Cần xác minh" already
        text = errors.CHECKPOINT.format(email=account.email)
        raise _StopError(errors.Failure("checkpoint", text, state_note=str(error))) from None
    except (
        LoginFailed,
        NotEligible,
        LaunchError,
        ProfileClosed,
        ProfileNotRunning,
        TimeoutError,
    ) as error:
        raise _StopError(_other(f"Đăng nhập Muse lỗi: {error or type(error).__name__}")) from None


@dataclass(frozen=True, slots=True)
class Place:
    """Where the profile's Firefox says it is: its exit's time zone and main language."""

    timezone: str | None = None
    locale: str | None = None


def place_of(db: Session, geoip: Any, profile_id: int) -> Place:
    """antidetect-audit F4: the time zone Camoucat gives the profile's Firefox (from its proxy's
    exit IP) and the language the launch fixes (`locale_for`), for tool-muse's Chrome."""
    profile = profiles.get_profile(db, profile_id)
    proxy = proxies.get_proxy(db, profile.proxy_id) if profile and profile.proxy_id else None
    if proxy is None or not proxy.exit_ip:
        return Place()
    timezone = geoip.timezone_of(proxy.exit_ip) if geoip is not None else None
    return Place(timezone, locale_for(proxy.country_code))


class _StopError(Exception):
    """Ends a send early with the failure to show."""

    def __init__(self, failure: errors.Failure) -> None:
        super().__init__(failure.text)
        self.failure = failure


def _refuse_held(account: muse_login.MuseAccount, cookies: list[dict]) -> None:
    """antidetect-audit F3: cookies carrying Meta's checkpoint mark never go to tool-muse (it
    would open Chrome on the held account up to four times) and are not logged in again: the
    send stops as D37's checkpoint, so the Gmail turns "Cần xác minh"."""
    if cookie_rules.flags(cookies).checkpoint:
        text = errors.CHECKPOINT.format(email=account.email)
        raise _StopError(errors.Failure("checkpoint", text, state_note=HELD_TEXT))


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
        kind = (row.kind if row is not None else None) or MuseKind.VIDEO
        job = _new_job(db, message_id, gmail_id, kind)
        job_id = job.id
        items = media_service.get_items(db, [link.media_id for link in message.media_links])
        media = [items[link.media_id] for link in message.media_links if link.media_id in items]
        body = message.body
    try:
        if gmail_id is None:
            raise _StopError(_other("Hội thoại chưa chọn Gmail Muse."))
        try:
            content = payload.check(body, media, kind)
        except payload.PayloadError as error:
            raise _StopError(_other(str(error))) from None
        with app.state.sessionmaker() as db:
            try:
                account = muse_login.muse_account(db, app.state.cipher, gmail_id)
            except NotEligible as error:
                raise _StopError(_other(f"Gmail này không dùng được cho Muse: {error}")) from None
            place = place_of(db, getattr(app.state, "geoip", None), account.profile_id)
            built = history.build(
                history_of(db, db.get(Message, message_id)), content.prompt, content.images
            )
            paths = [
                media_service.open_original(app.state.settings, item)[0] for item in built.images
            ]
        carried = history_note(built, len(content.images))
        # muse-login's block is a video quota: an image still goes (D36, spike S5)
        resting = account.blocked_until is not None and account.blocked_until > clock.now()
        if resting and kind == MuseKind.VIDEO:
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
        if carried:
            stage(carried)
        account_id = f"{ACCOUNT_PREFIX}{gmail_id}"
        cookies = _login(app, account, stage)
        _refuse_held(account, cookies)
        try:
            client.put_account(
                account_id,
                account.email,
                cookies,
                account.proxy_url,
                timezone=place.timezone,
                locale=place.locale,
            )
            if client.account(account_id).get("status") == "die":  # step 4.5: log in again, once
                with app.state.sessionmaker() as db:
                    muse_login.mark_expired(
                        db, gmail_id, "tool-muse báo Muse đã đăng xuất nick này"
                    )
                cookies = _login(app, account, stage)
                _refuse_held(account, cookies)
                client.put_account(
                    account_id,
                    account.email,
                    cookies,
                    account.proxy_url,
                    timezone=place.timezone,
                    locale=place.locale,
                )
            images = [
                payload.data_url(path, item) for path, item in zip(paths, built.images, strict=True)
            ]
            runner_id = client.submit(
                account_id,
                built.prompt,
                images,
                kind=kind,
                duration=payload.DURATION if kind == MuseKind.VIDEO else None,
                ratio=ratio,
                ref=f"msg-{message_id}",
            )
        except AccountRestingError as error:
            raise _StopError(errors.classify(error.info, account.email, kind)) from None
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
        note = errors.with_no_references("Đã gửi tool-muse", kind, len(content.images))
        if carried:
            note += f" · {carried[0].lower()}{carried[1:]}"
        chat_service.set_delivery(db, message_id, "sending", note=note)


# ---------- history (SPEC-muse-history.md) ----------


def history_of(db: Session, message: Message) -> list[history.Turn]:
    """The earlier outgoing messages of the conversation that Muse answered (a video, or a refusal
    after the job reached tool-muse), oldest first. Failures that are the Gmail's fault (logout,
    quota) or never reached Muse are left out: the user sends those again."""
    again = aliased(MuseJob)
    last_job = select(func.max(again.id)).where(again.message_id == Message.id).scalar_subquery()
    rows = db.execute(
        select(Message, MuseJob)
        .outerjoin(MuseJob, MuseJob.id == last_job)
        .where(
            Message.conversation_id == message.conversation_id,
            Message.direction == "out",
            Message.id < message.id,
            or_(
                Message.status == "sent",
                and_(
                    Message.status == "failed",
                    MuseJob.error_kind == "other",
                    MuseJob.runner_job_id.is_not(None),
                ),
            ),
        )
        .order_by(Message.id.desc())
        .limit(history.MAX_TURNS)
    ).all()
    turns = []
    for earlier, job in reversed(rows):
        ids = [link.media_id for link in earlier.media_links]
        items = media_service.get_items(db, ids)
        images = [
            items[media_id]
            for media_id in ids
            if media_id in items
            and items[media_id].kind == "image"
            and items[media_id].format in payload.IMAGE_FORMATS
        ]
        made = job.kind if job is not None else MuseKind.VIDEO  # what that send asked Muse for
        outcome = history.outcome(made == MuseKind.IMAGE, earlier.status == "sent")
        if earlier.body.strip():
            turns.append(history.Turn(earlier.body.strip(), images, outcome))
    return turns


def history_note(built: history.Built, own_images: int) -> str:
    """The note under a message that carries earlier messages ("" when it carries none)."""
    if not built.messages:
        return ""
    note = f"Đã kèm lịch sử {built.messages} tin, {len(built.images) - own_images} ảnh"
    return note + (f" (bớt {built.dropped_images} ảnh cũ)" if built.dropped_images else "")


# ---------- tracking (B8) ----------

OPEN = ("queued", "running")
VIDEO_TEXT = "Video Muse · {duration} giây · {email}"
# D41 (N12): Muse could not make the scene asked and sent a fallback video; its words go under it
NOTE_TEXT = "Muse: {note}"
MAX_NOTE = 500
IMAGE_TEXT = "Ảnh Muse · {ratio} · {email}"
CANCELLED = "Việc bị hủy trên tool-muse."
# D41 T5 (N12): fetching the video of a failed job from its thread
RECOVER_NOTE = "Đang dò lại thread để lấy video đã có (không gửi gì, không tốn lượt)"
THREAD_PREFIX = "https://muse.ai/thread/"
LOST = "tool-muse không còn việc này (dữ liệu của tool-muse đã mất?)."


def _email(db: Session, gmail_id: int | None) -> str:
    account = gmail_service.get_account(db, gmail_id) if gmail_id is not None else None
    return account.email if account is not None else "Gmail đã xóa"


def _note(view: dict) -> str:
    making = "Đang tạo ảnh" if view.get("kind") == MuseKind.IMAGE else "Đang tạo video"
    stage = str(view.get("stage") or "").strip() or (
        "Đang chờ tới lượt" if view.get("status") == "queued" else making
    )
    progress = view.get("progress")
    return f"{stage} · {int(progress)}%" if progress else stage


def _ratio_of(view: dict, fallback: str) -> str:
    """The frame of a finished image from its size (1152x2048 is 9:16), else the conversation's."""
    try:
        width, height = int(view.get("width") or 0), int(view.get("height") or 0)
    except (TypeError, ValueError):
        return fallback
    if not (width and height):
        return fallback
    shapes = {ratio: int(ratio.split(":")[0]) / int(ratio.split(":")[1]) for ratio in RATIOS}
    return min(shapes, key=lambda ratio: abs(shapes[ratio] - width / height))


def _deliver(app: FastAPI, job_id: int, view: dict, client: ToolMuseClient) -> None:
    """The video or image is ready (by the job's kind, D36): into the media store, as an incoming
    message, the outgoing one "sent"."""
    with app.state.sessionmaker() as db:
        job = db.get(MuseJob, job_id)
        message = db.get(Message, job.message_id) if job and job.message_id else None
        if job is None or message is None:
            return
        conversation_id, message_id, runner_id = (
            message.conversation_id,
            message.id,
            job.runner_job_id,
        )
        kind = job.kind or MuseKind.VIDEO
        email = _email(db, job.gmail_account_id)
        row = settings_of(db, conversation_id)
        ratio = row.ratio if row is not None else "9:16"
    with tempfile.TemporaryFile() as out:
        content_type = client.download(runner_id, out)
        out.seek(0)
        with app.state.sessionmaker() as db:
            stored = media_service.store_file(
                db,
                app.state.settings,
                out,
                payload.result_name(conversation_id, message_id, kind, content_type),
                source="incoming",
            )
            if kind == MuseKind.IMAGE:
                body = IMAGE_TEXT.format(ratio=_ratio_of(view, ratio), email=email)
            else:
                duration = round(float(view.get("duration") or payload.DURATION))
                body = VIDEO_TEXT.format(duration=duration, email=email)
            if note := str(view.get("note") or "").strip()[:MAX_NOTE]:
                body += "\n" + NOTE_TEXT.format(note=note)
            chat_service.add_incoming(
                db,
                conversation_id,
                body=body,
                media_ids=[stored.item.id],
                # the outgoing message holds runner_id itself
                external_id=f"{runner_id}-{kind}",
            )
            chat_service.set_delivery(db, message_id, "sent", external_id=runner_id)
            job = db.get(MuseJob, job_id)
            job.status, job.result_media_id, job.thread_url = (
                "done",
                stored.item.id,
                str(view.get("thread") or "")[:300],
            )
            db.commit()
    client.ack(runner_id)


def _clean_orphan(job: MuseJob, view: dict | None, client: ToolMuseClient) -> bool:
    """A job whose conversation was deleted: cancel it on tool-muse, clean it up once it stopped.
    True when the row can go."""
    status = (view or {}).get("status")
    if view is None:
        return True
    if status in OPEN:
        client.cancel(job.runner_job_id)
        return False
    client.ack(job.runner_job_id)
    return True


def track(app: FastAPI, client: ToolMuseClient) -> None:
    """One look at every open job on tool-muse (the tracker thread calls this every few seconds)."""
    with app.state.sessionmaker() as db:
        open_jobs = list(
            db.scalars(
                select(MuseJob).where(MuseJob.status.in_(OPEN), MuseJob.runner_job_id.is_not(None))
            )
        )
        rows = [
            (job.id, job.runner_job_id, job.message_id, job.gmail_account_id, job.kind)
            for job in open_jobs
        ]
    if not rows:
        return
    try:
        views = {view["id"]: view for view in client.jobs([row[1] for row in rows])}
    except ToolMuseError as error:  # tool-muse restarting: look again next round
        logger.warning("muse-bridge: tool-muse unreachable while tracking: %s", error)
        return
    for job_id, runner_id, message_id, gmail_id, kind in rows:
        view = views.get(runner_id)
        try:
            _track_one(app, client, job_id, message_id, gmail_id, view, kind or MuseKind.VIDEO)
        except ToolMuseError as error:
            logger.warning("muse-bridge: job %s not updated this round: %s", job_id, error)


def _track_one(
    app: FastAPI,
    client: ToolMuseClient,
    job_id: int,
    message_id: int | None,
    gmail_id: int | None,
    view: dict | None,
    kind: str = MuseKind.VIDEO,
) -> None:
    if message_id is None:  # the conversation was deleted (D28)
        with app.state.sessionmaker() as db:
            job = db.get(MuseJob, job_id)
            if job is not None and _clean_orphan(job, view, client):
                db.delete(job)
                db.commit()
        return
    if view is None:
        fail(app, job_id, _other(LOST))
        return
    status = view.get("status")
    if status in OPEN:
        with app.state.sessionmaker() as db:
            job = db.get(MuseJob, job_id)
            job.status, job.thread_url = status, str(view.get("thread") or job.thread_url)[:300]
            db.commit()
            message = db.get(Message, message_id)
            images = len(message.media_links) if message is not None else 0
            note = errors.with_no_references(_note(view), kind, images)
            if (
                message is not None
                and message.status == "sending"
                and message.delivery_note != note
            ):
                chat_service.set_delivery(db, message_id, "sending", note=note)
        return
    if status == "done":
        _deliver(app, job_id, view, client)
        return
    with app.state.sessionmaker() as db:
        email = _email(db, gmail_id)
    failure = _other(CANCELLED) if status == "cancelled" else errors.classify(view, email, kind)
    fail(app, job_id, failure)
    client.ack(view["id"])


# ---------- D41 T5 (N12): fetch the video Muse made in the thread of a failed job ----------


class RecoverError(ValueError):
    """The job cannot be fetched again; the message says why, in Vietnamese."""


def recover_video(app: FastAPI, job_id: int, client: ToolMuseClient) -> str:
    """Ask tool-muse to look at the thread of a failed video job and take the video Muse made there
    (it sends nothing and spends no quota). The job and its message go back to "sending"; the
    tracker delivers the video like any other. Uses the account tool-muse already holds: no login
    from here (the bench retest of 2026-12-26 lost Muse's fallback videos this way)."""
    with app.state.sessionmaker() as db:
        job = db.get(MuseJob, job_id)
        if job is None:
            raise RecoverError(f"Không có việc #{job_id}.")
        if (job.kind or MuseKind.VIDEO) != MuseKind.VIDEO:
            raise RecoverError(f"Việc #{job_id}: Chỉ lấy lại được video.")
        if job.status != "failed":
            raise RecoverError(
                f"Việc #{job_id} đang ở trạng thái {job.status}: chỉ lấy lại việc đã thất bại."
            )
        thread = (job.thread_url or "").strip()
        if not thread.startswith(THREAD_PREFIX):
            raise RecoverError(f"Việc #{job_id} không có thread muse.ai.")
        message = db.get(Message, job.message_id) if job.message_id else None
        if message is None:
            raise RecoverError(f"Việc #{job_id}: tin gửi của việc này không còn.")
        gmail_id, message_id, body = job.gmail_account_id, message.id, message.body
    account_id = f"{ACCOUNT_PREFIX}{gmail_id}"
    try:
        if client.account(account_id).get("status") == "die":
            raise RecoverError(
                f"Việc #{job_id}: phiên Muse của Gmail này trên tool-muse đã hết; "
                "gửi một tin mới để đăng nhập lại rồi lấy lại sau."
            )
        runner_id = client.submit(
            account_id,
            body or "Lấy lại video",
            [],
            kind=MuseKind.VIDEO,
            duration=payload.DURATION,
            ratio="9:16",
            ref=f"msg-{message_id}",
            recheck=thread,
        )
    except ToolMuseError as error:
        raise RecoverError(f"Việc #{job_id}: {error}") from None
    with app.state.sessionmaker() as db:
        job = db.get(MuseJob, job_id)
        job.runner_job_id, job.status, job.error_kind, job.error = runner_id, "queued", "", ""
        db.commit()
        chat_service.set_delivery(db, message_id, "sending", note=RECOVER_NOTE)
    return f"Việc #{job_id}: đang dò lại {thread} (việc tool-muse {runner_id})."
