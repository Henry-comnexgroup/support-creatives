"""How a Gmail's Muse state reads, and whether its quota block still holds. Pure logic."""

from datetime import datetime

from app.web.render import LOCAL_TZ

STATE_LABELS = {
    "none": "Chưa có cookie",
    "live": "Cookie sống",
    "expired": "Cookie hết hạn",
    "login_failed": "Đăng nhập lỗi",
}
NEEDS_LOGIN = ("none", "expired", "login_failed")


def state_label(state: str, cookies_at: datetime | None = None, message: str = "") -> str:
    """ "Cookie sống (xuất lúc 25/12 14:30)", "Đăng nhập lỗi: <lý do>", "Chưa có cookie"..."""
    label = STATE_LABELS.get(state, state)
    if state == "live" and cookies_at is not None:
        return f"{label} (xuất lúc {cookies_at.astimezone(LOCAL_TZ).strftime('%d/%m %H:%M')})"
    if state == "login_failed" and message:
        return f"{label}: {message}"
    return label


def is_blocked(blocked_until: datetime | None, now: datetime) -> bool:
    """A quota block ends by itself once its time has passed."""
    return blocked_until is not None and blocked_until > now
