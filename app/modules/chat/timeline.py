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
