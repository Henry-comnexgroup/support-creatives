import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.gmail_accounts.models import COOKIE_STATES, STATUS_LABELS, STATUSES, GmailAccount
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


def test_a_new_account_has_no_code_and_no_cookie(db: Session) -> None:
    account = add(db)

    assert (account.extra_code_encrypted, account.cookies_encrypted) == ("", "")
    assert account.cookie_state == "" and account.cookie_tried_at is None
    assert not account.has_extra_code and not account.has_cookie
    assert account.cookie_state_label == ""


@pytest.mark.parametrize(
    ("state", "label"),
    [("untried", "Chưa thử"), ("used", "Đã đăng nhập Muse được"), ("dead", "Không vào được Muse")],
)
def test_cookie_state_labels(db: Session, state: str, label: str) -> None:
    account = add(db, cookies_encrypted="gAAAA-cookie", cookie_state=state)

    assert account.has_cookie and account.cookie_state_label == label
    assert state in COOKIE_STATES


def test_repr_hides_the_code_and_the_cookie(db: Session) -> None:
    account = add(db, extra_code_encrypted="gAAAA-secret-code", cookies_encrypted="gAAAA-secret-ck")

    assert account.has_extra_code
    assert "-code" not in repr(account) and "-ck" not in repr(account)
