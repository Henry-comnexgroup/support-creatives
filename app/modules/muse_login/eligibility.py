"""Which Gmail can be used for Muse (SPEC-muse-login, assumption 1). Pure logic, no database."""

from dataclasses import dataclass

from app.modules.gmail_accounts.models import STATUS_LABELS

USABLE_STATUSES = ("new", "active")  # "Chưa dùng", "Đang dùng"


@dataclass(frozen=True)
class Candidate:
    """What the rule needs to know about a Gmail and the profile it belongs to."""

    gmail_id: int
    email: str
    status: str
    profile_id: int | None = None
    profile_name: str = ""
    profile_gmail_count: int = 0
    proxy_id: int | None = None


def problem(candidate: Candidate) -> str | None:
    """Why this Gmail cannot be used for Muse, or None when it can."""
    if candidate.status not in USABLE_STATUSES:
        label = STATUS_LABELS.get(candidate.status, candidate.status)
        return (
            f'Gmail {candidate.email} đang ở trạng thái "{label}"; '
            'Muse chỉ dùng Gmail "Chưa dùng" hoặc "Đang dùng"'
        )
    if candidate.profile_id is None:
        return f"Gmail {candidate.email} chưa thuộc profile nào"
    if candidate.profile_gmail_count > 1:
        return (
            f"Profile {candidate.profile_name} có {candidate.profile_gmail_count} Gmail; "
            "Muse cần mỗi profile 1 Gmail"
        )
    if candidate.proxy_id is None:
        return f"Profile {candidate.profile_name} chưa có proxy: Muse chặn IP Việt Nam"
    return None
