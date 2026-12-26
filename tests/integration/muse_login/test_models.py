"""muse-login T1: the muse_accounts table follows its Gmail."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.gmail_accounts import service as gmail_service
from app.modules.muse_login.models import MuseAccountRow
from tests.integration.profiles.conftest import add_gmail


def test_a_new_row_starts_with_no_cookies_and_state_none(db: Session) -> None:
    account = add_gmail(db)
    db.add(MuseAccountRow(gmail_account_id=account.id))
    db.commit()

    row = db.get(MuseAccountRow, account.id)

    assert row is not None
    assert (row.state, row.cookies, row.cookies_at, row.blocked_until) == ("none", "", None, None)


def test_deleting_the_gmail_deletes_its_muse_row(db: Session) -> None:
    account = add_gmail(db)
    db.add(MuseAccountRow(gmail_account_id=account.id, state="live", cookies="enc"))
    db.commit()

    gmail_service.delete_account(db, account)
    db.expire_all()

    assert db.scalars(select(MuseAccountRow)).all() == []
