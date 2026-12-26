"""What to tell the user when a send to tool-muse fails, and what to record on the Gmail.

Every sentence the user sees comes from here (SPEC-muse-bridge.md, "Lỗi báo cho người dùng").
Times are Vietnam time, like the other pages.
"""

from dataclasses import dataclass, replace
from datetime import UTC, datetime

from app.modules.muse_bridge.models import MAX_ERROR
from app.web.render import LOCAL_TZ

WEEKLY_REASON = "limit tuần"  # tool-muse's limit_until label for a weekly quota

COOKIE_EXPIRED = (
    "Cookie Muse của {email} đã hết hạn. Chọn Gmail khác, hoặc bấm Gửi lại để đăng nhập lại."
)
QUOTA_WEEK = (
    "{email} đã hết lượt video tuần này, dùng lại từ {when}. Chọn Gmail khác rồi bấm Gửi lại."
)
QUOTA_TIME = "{email} đang hết lượt, dùng lại từ {when}. Chọn Gmail khác rồi bấm Gửi lại."
# D36: Muse counts images apart from videos; an image quota is said as such and blocks nothing
QUOTA_IMAGE = "{email} đã hết lượt ảnh, dùng lại từ {when}. Chọn Gmail khác rồi bấm Gửi lại."
QUOTA_IMAGE_UNDATED = "{email} đã hết lượt ảnh. Chọn Gmail khác rồi bấm Gửi lại."
UNKNOWN = "tool-muse báo lỗi không rõ"
PICK = "Chọn Gmail khác rồi bấm Gửi lại."
# D36 (L4): said instead of PICK when no other Gmail can take the send
NONE_LEFT = "Không còn Gmail nào còn lượt: thêm Gmail mới, hoặc đợi tới lúc đó rồi bấm Gửi lại."
NONE_LEFT_UNDATED = "Không còn Gmail nào còn lượt: thêm Gmail mới rồi bấm Gửi lại."
SAFETY_PREFIX = "Muse từ chối: bộ lọc an toàn"  # tool-muse's refusal for Muse's safety check (D36)
# D39: say what Muse blocks (bench 2026-12-26: a person in underwear, in the reference or in the
# words) and what to send instead
SAFETY = (
    "Muse từ chối: bộ lọc an toàn chặn yêu cầu này. "
    "Muse hay chặn ảnh kèm hoặc mô tả có người mặc đồ lót; "
    "đổi sang ảnh sản phẩm không có người, hoặc mô tả trang phục kín hơn, rồi gửi lại."
)
# D37: Meta holds the Gmail at a check a person must pass; the Gmail turns "Cần xác minh"
CHECKPOINT_PICK = "trong lúc chờ, chọn Gmail khác rồi bấm Gửi lại."
CHECKPOINT_NONE_LEFT = (
    "không còn Gmail nào khác dùng được: thêm Gmail mới, "
    "hoặc xác minh xong Gmail này rồi bấm Gửi lại."
)
CHECKPOINT = (
    'Meta đang bắt xác minh {email}. Gmail này đã chuyển sang "Cần xác minh" để xử lý tay; '
    + CHECKPOINT_PICK
)
# D36: a video sent without images is made from the words alone; said under the message
NO_REFERENCES = "Không kèm ảnh tham chiếu: Muse tạo video chỉ từ chữ"


def with_no_references(note: str, kind: str, images: int) -> str:
    """The note under a sending message, with NO_REFERENCES after it for a video with no image."""
    return f"{note} · {NO_REFERENCES}" if kind == "video" and not images else note


@dataclass(frozen=True, slots=True)
class Failure:
    """kind: "logout" | "quota_week" | "quota_time" | "checkpoint" | "other".

    MuseJob.error_kind keeps `stored_kind`: its CHECK has no "checkpoint" (D37, plan decision 13).
    """

    kind: str
    text: str
    until: datetime | None = None  # UTC; quota only
    muse_message: str = ""  # Muse's own words (limitMsg), kept on the Gmail as block_message
    image: bool = False  # an image job's failure: its quota is not muse-login's (video) block
    state_note: str = ""  # checkpoint only: the reason muse-login keeps on the Gmail (D37)

    @property
    def stored_kind(self) -> str:
        """What MuseJob.error_kind keeps: "checkpoint" goes in as "other" (never read back)."""
        return "other" if self.kind == "checkpoint" else self.kind

    @property
    def block_kind(self) -> str | None:
        """What muse-login records: "week" | "time" for a video quota, None otherwise."""
        if self.image:
            return None
        return {"quota_week": "week", "quota_time": "time"}.get(self.kind)


def _local(until: datetime) -> datetime:
    return until.astimezone(LOCAL_TZ)


def quota_text(kind: str, email: str, until: datetime) -> str:
    """kind "week": "01/01 08:00"; kind "time": "14:30 25/12" (the time first, as it is soon)."""
    local = _local(until)
    if kind in ("week", "quota_week"):
        return QUOTA_WEEK.format(email=email, when=local.strftime("%d/%m %H:%M"))
    return QUOTA_TIME.format(email=email, when=local.strftime("%H:%M %d/%m"))


def _until(raw: object) -> datetime | None:
    try:
        seconds = float(raw or 0)
    except (TypeError, ValueError):
        return None
    return datetime.fromtimestamp(seconds, UTC) if seconds > 0 else None


def classify(job: dict, email: str, kind: str = "video") -> Failure:
    """A failed tool-muse job (or a 409 body for a resting account) → what to show and keep.
    kind is the job's (D36): an image quota is said as one and kept off the Gmail."""
    error_kind = str(job.get("errorKind") or "")
    if error_kind == "logout":
        return Failure("logout", COOKIE_EXPIRED.format(email=email))
    if error_kind == "checkpoint":
        return Failure("checkpoint", CHECKPOINT.format(email=email))
    if error_kind == "quota":
        until = _until(job.get("limitUntil"))
        muse = str(job.get("limitMsg") or "")[:600]
        weekly = job.get("limitReason") == WEEKLY_REASON
        name = "quota_week" if weekly else "quota_time"
        if kind == "image":
            if until is None:
                return Failure(name, QUOTA_IMAGE_UNDATED.format(email=email), None, muse, True)
            when = _local(until).strftime("%d/%m %H:%M" if weekly else "%H:%M %d/%m")
            return Failure(name, QUOTA_IMAGE.format(email=email, when=when), until, muse, True)
        if until is None:  # no date to give: say it without one rather than invent it
            text = f"{email} đã hết lượt video. Chọn Gmail khác rồi bấm Gửi lại."
            return Failure(name, text, None, muse)
        return Failure(name, quota_text(name, email, until), until, muse)
    text = str(job.get("error") or "").strip() or UNKNOWN
    if error_kind == "refusal" and text.startswith(SAFETY_PREFIX):
        return Failure("other", SAFETY)
    return Failure("other", text[:MAX_ERROR])


def none_left(failure: Failure) -> Failure:
    """A quota or checkpoint failure when no other Gmail can take the send: do not send the user
    to pick one."""
    if failure.kind == "checkpoint" and failure.text.endswith(CHECKPOINT_PICK):
        return replace(
            failure, text=failure.text.removesuffix(CHECKPOINT_PICK) + CHECKPOINT_NONE_LEFT
        )
    if failure.kind not in ("quota_week", "quota_time") or not failure.text.endswith(PICK):
        return failure
    tail = NONE_LEFT if failure.until is not None else NONE_LEFT_UNDATED
    return replace(failure, text=failure.text.removesuffix(PICK) + tail)


def blocked(kind: str, email: str, until: datetime) -> Failure:
    """The Gmail is still inside a quota block recorded by muse-login: fail before tool-muse."""
    name = "quota_week" if kind == "week" else "quota_time"
    return Failure(name, quota_text(name, email, until), until)
