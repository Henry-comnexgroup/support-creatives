import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.gmail_accounts.models import STATUS_LABELS, STATUSES, GmailAccount
from app.modules.identity.models import Role


def add(db: Session, **values: object) -> GmailAccount:
    account = GmailAccount(
        **({"email": "ban.hang@gmail.com", "password_encrypted": "gAAAA-pw"} | values)
    )
    db.add(account)
    db.commit()
    return account


def test_defaults_and_labels(db: Session) -> None:
    account = add(db)

    assert account.status == "new" and account.status_label == "Chưa dùng"
    assert (account.recovery_email, account.recovery_phone, account.notes) == ("", "", "")
    assert not account.has_totp and not account.has_backup_codes
    assert set(STATUSES) == set(STATUS_LABELS)


def test_flags_follow_the_stored_secrets(db: Session) -> None:
    account = add(db, totp_secret_encrypted="gAAAA-totp", backup_codes_encrypted="gAAAA-codes")

    assert account.has_totp and account.has_backup_codes


def test_email_is_unique(db: Session) -> None:
    add(db)

    with pytest.raises(IntegrityError):
        add(db)


def test_repr_hides_every_secret(db: Session) -> None:
    account = add(
        db,
        password_encrypted="gAAAA-secret-pw",
        totp_secret_encrypted="gAAAA-secret-totp",
        backup_codes_encrypted="gAAAA-secret-codes",
    )

    text = repr(account)
    assert not any(part in text for part in ("-pw", "-totp", "-codes"))
    assert "ban.hang@gmail.com" in text


def test_member_no_longer_gets_the_gmail_permissions_by_default(db: Session) -> None:
    member = db.scalars(select(Role).where(Role.key == "member")).one()

    gmail = {"gmail.view", "gmail.manage", "gmail.reveal"}
    assert not gmail & {p.key for p in member.permissions}  # D27
