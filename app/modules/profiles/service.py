"""What other modules and the pages ask of profiles."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.gmail_accounts import service as gmail_service
from app.modules.profiles.models import Profile, ProfileGmailAccount
from app.modules.proxies import service as proxy_service

_counters_registered = False


def proxy_users(db: Session, proxy_id: int) -> int:
    """How many profiles use this proxy."""
    stmt = select(func.count()).select_from(Profile).where(Profile.proxy_id == proxy_id)
    return db.scalar(stmt) or 0


def gmail_users(db: Session, account_id: int) -> int:
    """How many profiles hold this Gmail account (0 or 1)."""
    stmt = (
        select(func.count())
        .select_from(ProfileGmailAccount)
        .where(ProfileGmailAccount.gmail_account_id == account_id)
    )
    return db.scalar(stmt) or 0


def register_usage_counters() -> None:
    """Tell proxies and gmail-accounts what profiles use, so they refuse to delete it.

    The counters hold no state (they read the database they are given), so one registration
    per process serves every app, including the many apps a test run creates.
    """
    global _counters_registered
    if _counters_registered:
        return
    proxy_service.register_usage_counter(proxy_users)
    gmail_service.register_usage_counter(gmail_users)
    _counters_registered = True
