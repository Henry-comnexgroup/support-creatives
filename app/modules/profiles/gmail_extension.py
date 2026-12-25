"""D34: what profiles adds to /gmail, through gmail-accounts' `AccountExtension`.

gmail-accounts never imports profiles; profiles registers this once per process (the functions
read the database they are given and hold no state, like the usage counters).
"""

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.gmail_accounts import service as gmail_service
from app.modules.gmail_accounts.service import AccountExtension, RowInfo
from app.modules.profiles.models import Profile, ProfileGmailAccount
from app.modules.profiles.permissions import PROFILES_MANAGE, PROFILES_VIEW
from app.modules.profiles.service import taken_gmail_ids
from app.modules.proxies import service as proxy_service


@dataclass(frozen=True, slots=True)
class GmailProfile:
    """The profile holding one account, as its cell shows it."""

    profile_id: int
    profile_name: str
    gmail_count: int
    proxy_label: str  # "" without a proxy
    proxy_country: str
    proxy_failed: bool


def rows(db: Session, account_ids: list[int]) -> dict[int, RowInfo]:
    """The profile of each account that has one (two queries and one lookup per page)."""
    if not account_ids:
        return {}
    links = db.execute(
        select(ProfileGmailAccount.gmail_account_id, Profile)
        .join(Profile, Profile.id == ProfileGmailAccount.profile_id)
        .where(ProfileGmailAccount.gmail_account_id.in_(account_ids))
    ).all()
    profile_ids = {profile.id for _gmail_id, profile in links}
    counts: dict[int, int] = {
        profile_id: count
        for profile_id, count in db.execute(
            select(ProfileGmailAccount.profile_id, func.count())
            .where(ProfileGmailAccount.profile_id.in_(profile_ids))
            .group_by(ProfileGmailAccount.profile_id)
        )
    }
    proxies = proxy_service.get_proxies(
        db, [profile.proxy_id for _gmail_id, profile in links if profile.proxy_id]
    )
    found: dict[int, RowInfo] = {}
    for gmail_id, profile in links:
        proxy = proxies.get(profile.proxy_id) if profile.proxy_id else None
        found[gmail_id] = RowInfo(
            GmailProfile(
                profile_id=profile.id,
                profile_name=profile.name,
                gmail_count=counts.get(profile.id, 1),
                proxy_label=proxy.label if proxy else "",
                proxy_country=(proxy.country_code or "") if proxy else "",
                proxy_failed=proxy is not None and proxy.status == "error",
            )
        )
    return found


EXTENSION = AccountExtension(
    view_permission=PROFILES_VIEW,
    manage_permission=PROFILES_MANAGE,
    header="Profile",
    cell_template="profiles/_gmail_cell.html",
    bulk_template="profiles/_gmail_bulk.html",
    rows=rows,
    filter_param="profile",
    filter_label="Profile",
    held_ids=taken_gmail_ids,
)

_registered = False


def register_once() -> None:
    global _registered
    if _registered:
        return
    gmail_service.register_extension(EXTENSION)
    _registered = True
