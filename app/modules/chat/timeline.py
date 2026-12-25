"""How times read in the chat (Vietnam time, like every other page)."""

from datetime import datetime, timedelta

from app.web.render import LOCAL_TZ


def list_time(value: datetime | None, now: datetime) -> str:
    """The conversation list: "09:21" today, "Hôm qua", "24/12" this year, "24/12/2025" before."""
    if value is None:
        return ""
    local, today = value.astimezone(LOCAL_TZ), now.astimezone(LOCAL_TZ).date()
    if local.date() == today:
        return local.strftime("%H:%M")
    if local.date() == today - timedelta(days=1):
        return "Hôm qua"
    if local.year == today.year:
        return local.strftime("%d/%m")
    return local.strftime("%d/%m/%Y")


SEPARATOR_GAP = timedelta(minutes=15)
PREVIEW_LENGTH = 120


def separator_label(previous: datetime | None, current: datetime, now: datetime) -> str | None:
    """The time mark shown above a message: before the first one, and after a 15-minute pause."""
    if previous is not None and current - previous < SEPARATOR_GAP:
        return None
    local, today = current.astimezone(LOCAL_TZ), now.astimezone(LOCAL_TZ).date()
    clock_time = local.strftime("%H:%M")
    if local.date() == today:
        return clock_time
    if local.date() == today - timedelta(days=1):
        return f"Hôm qua {clock_time}"
    return local.strftime("%d/%m/%Y %H:%M")


def preview(body: str, kinds: list[str]) -> str:
    """The last message in the conversation list: its text, or "[2 ảnh, 1 video]"."""
    text = " ".join(body.split())
    if text:
        return text if len(text) <= PREVIEW_LENGTH else text[: PREVIEW_LENGTH - 1] + "…"
    parts = []
    for kind, label in (("image", "ảnh"), ("video", "video")):
        count = kinds.count(kind)
        if count:
            parts.append(f"{count} {label}")
    return f"[{', '.join(parts)}]" if parts else ""
