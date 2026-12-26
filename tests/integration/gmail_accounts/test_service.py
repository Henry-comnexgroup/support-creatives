from datetime import UTC, datetime

import pytest
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.crypto import Cipher
from app.modules.gmail_accounts import service, totp
from app.modules.gmail_accounts.models import GmailAccount
from app.modules.gmail_accounts.parsing import AccountLineError
from app.modules.gmail_accounts.service import (
    GmailActionError,
    GmailFilter,
    GmailForm,
    GmailFormError,
)
from app.modules.identity import clock
from tests.integration.gmail_accounts.conftest import RFC_SECRET, add_account


@pytest.fixture
def cipher(app: FastAPI) -> Cipher:
    return app.state.cipher


def form(**values: object) -> GmailForm:
    return GmailForm(**({"email": "ban.hang@gmail.com", "password": "mat-khau-1"} | values))  # type: ignore[arg-type]


def make(db: Session, cipher: Cipher, email: str = "ban.hang@gmail.com", **values: object):  # type: ignore[no-untyped-def]
    return service.create_account(db, cipher, form(email=email, **values))


# ---------- secrets ----------


def test_secrets_are_stored_encrypted_and_revealed_on_demand(db: Session, cipher: Cipher) -> None:
    account = make(
        db,
        cipher,
        password="mật-khẩu",
        totp_secret="gezd gnbv " + RFC_SECRET[8:],
        backup_codes="1111 2222",
    )

    for stored in (
        account.password_encrypted,
        account.totp_secret_encrypted,
        account.backup_codes_encrypted,
    ):
        assert (
            stored
            and "mật-khẩu" not in stored
            and RFC_SECRET not in stored
            and "1111" not in stored
        )
    secrets = service.reveal(cipher, account)
    assert (secrets.password, secrets.totp_secret, secrets.backup_codes) == (
        "mật-khẩu",
        RFC_SECRET,
        "1111 2222",
    )
    assert "mật-khẩu" not in repr(account) and "mật-khẩu" not in repr(secrets)


def test_accounts_without_optional_secrets_reveal_empty_strings(
    db: Session, cipher: Cipher
) -> None:
    secrets = service.reveal(cipher, make(db, cipher))

    assert secrets.totp_secret == "" and secrets.backup_codes == ""


def test_email_is_stored_lowercase_and_fields_are_trimmed(db: Session, cipher: Cipher) -> None:
    account = make(
        db,
        cipher,
        email="  Ban.Hang@Gmail.COM ",
        recovery_email=" Khoi.Phuc@Example.com ",
        recovery_phone=" +84 912 345 678 ",
        notes="  ghi chú  ",
    )

    assert account.email == "ban.hang@gmail.com"
    assert account.recovery_email == "khoi.phuc@example.com"
    assert account.recovery_phone == "+84 912 345 678"
    assert account.notes == "ghi chú" and account.status == "new"


@pytest.mark.parametrize(
    ("values", "field", "message"),
    [
        ({"email": ""}, "email", "Email không hợp lệ."),
        ({"email": "khong-phai-email"}, "email", "Email không hợp lệ."),
        ({"password": ""}, "password", "Nhập mật khẩu."),
        ({"password": "x" * 201}, "password", "Mật khẩu tối đa 200 ký tự."),
        ({"recovery_email": "sai"}, "recovery_email", "Email khôi phục không hợp lệ."),
        (
            {"recovery_phone": "gọi tôi"},
            "recovery_phone",
            "Số điện thoại chỉ gồm số, dấu cách và + - ( ) .",
        ),
        ({"recovery_phone": "1" * 33}, "recovery_phone", "Số điện thoại tối đa 32 ký tự."),
        (
            {"totp_secret": "123!"},
            "totp_secret",
            "Khóa 2FA chỉ gồm chữ cái A-Z và số 2-7 (dạng base32).",
        ),
        ({"backup_codes": "x" * 2001}, "backup_codes", "Mã dự phòng tối đa 2.000 ký tự."),
        ({"status": "lạ"}, "status", "Trạng thái không hợp lệ."),
        ({"notes": "x" * 1001}, "notes", "Ghi chú tối đa 1.000 ký tự."),
    ],
)
def test_validation_errors_per_field(
    db: Session, cipher: Cipher, values: dict[str, str], field: str, message: str
) -> None:
    with pytest.raises(GmailFormError) as error:
        service.create_account(db, cipher, form(**values))

    assert error.value.errors[field] == message


def test_every_error_is_reported_at_once(db: Session, cipher: Cipher) -> None:
    with pytest.raises(GmailFormError) as error:
        service.create_account(db, cipher, form(email="sai", password=""))

    assert set(error.value.errors) == {"email", "password"}


def test_duplicate_email_is_refused_whatever_the_case(db: Session, cipher: Cipher) -> None:
    make(db, cipher)

    with pytest.raises(GmailFormError) as error:
        make(db, cipher, email="BAN.HANG@gmail.com")

    assert error.value.errors == {"email": "Email này đã có trong danh sách."}


# ---------- editing ----------


def test_blank_secrets_keep_the_stored_ones(db: Session, cipher: Cipher) -> None:
    account = make(db, cipher, totp_secret=RFC_SECRET, backup_codes="abc")

    service.update_account(db, cipher, account, form(password="", notes="đổi ghi chú"))

    secrets = service.reveal(cipher, account)
    assert (secrets.password, secrets.totp_secret, secrets.backup_codes) == (
        "mat-khau-1",
        RFC_SECRET,
        "abc",
    )
    assert account.notes == "đổi ghi chú"


def test_typed_secrets_replace_the_stored_ones(db: Session, cipher: Cipher) -> None:
    account = make(db, cipher, totp_secret=RFC_SECRET, backup_codes="abc")

    service.update_account(
        db,
        cipher,
        account,
        form(password="moi", totp_secret="JBSWY3DPEHPK3PXP", backup_codes="xyz"),
    )

    secrets = service.reveal(cipher, account)
    assert (secrets.password, secrets.totp_secret, secrets.backup_codes) == (
        "moi",
        "JBSWY3DPEHPK3PXP",
        "xyz",
    )


def test_clear_flags_drop_only_their_own_secret(db: Session, cipher: Cipher) -> None:
    account = make(db, cipher, totp_secret=RFC_SECRET, backup_codes="abc")

    service.update_account(db, cipher, account, form(password="", clear_totp=True))

    assert not account.has_totp and account.has_backup_codes
    service.update_account(db, cipher, account, form(password="", clear_backup_codes=True))
    assert not account.has_backup_codes
    assert service.reveal(cipher, account).password == "mat-khau-1"


def test_a_typed_value_wins_over_its_clear_flag(db: Session, cipher: Cipher) -> None:
    account = make(db, cipher, totp_secret=RFC_SECRET)

    service.update_account(
        db, cipher, account, form(password="", totp_secret="JBSWY3DPEHPK3PXP", clear_totp=True)
    )

    assert service.reveal(cipher, account).totp_secret == "JBSWY3DPEHPK3PXP"


def test_an_account_may_keep_its_own_email_and_change_it(db: Session, cipher: Cipher) -> None:
    account = make(db, cipher)
    other = make(db, cipher, email="khac@gmail.com")

    service.update_account(db, cipher, account, form(password="", status="active"))
    service.update_account(
        db, cipher, account, form(password="", email="moi@gmail.com", status="active")
    )
    with pytest.raises(GmailFormError):
        service.update_account(db, cipher, other, form(password="", email="moi@gmail.com"))

    assert (account.email, account.status) == ("moi@gmail.com", "active")


def test_form_of_an_account_never_carries_secrets(db: Session, cipher: Cipher) -> None:
    account = make(db, cipher, totp_secret=RFC_SECRET, backup_codes="abc", notes="ghi chú")

    loaded = GmailForm.of(account)

    assert (loaded.password, loaded.totp_secret, loaded.backup_codes) == ("", "", "")
    assert (loaded.email, loaded.notes, loaded.status) == ("ban.hang@gmail.com", "ghi chú", "new")


# ---------- deleting and usage ----------


def test_usage_counters_add_up_and_can_be_removed(db: Session, cipher: Cipher) -> None:
    account = make(db, cipher)
    first = service.register_usage_counter(lambda _db, _id: 1)
    second = service.register_usage_counter(lambda _db, _id: 2)

    assert service.usage_count(db, account.id) == 3
    first()
    second()
    assert service.usage_count(db, account.id) == 0


def test_delete_account(db: Session, cipher: Cipher) -> None:
    account = make(db, cipher)

    service.delete_account(db, account)

    assert db.scalar(select(GmailAccount)) is None


def test_an_account_given_to_a_profile_cannot_be_deleted(
    db: Session, cipher: Cipher, in_use: set[int]
) -> None:
    account = make(db, cipher)
    in_use.add(account.id)

    with pytest.raises(GmailActionError, match="1 profile"):
        service.delete_account(db, account)

    assert db.get(GmailAccount, account.id) is not None


def test_delete_many_skips_accounts_in_use(db: Session, cipher: Cipher, in_use: set[int]) -> None:
    ids = [make(db, cipher, email=f"u{i}@gmail.com").id for i in range(4)]
    in_use.add(ids[1])

    assert service.delete_many(db, ids) == (3, 1)
    assert [a.id for a in db.scalars(select(GmailAccount))] == [ids[1]]


def test_set_status_many(db: Session, cipher: Cipher) -> None:
    ids = [make(db, cipher, email=f"u{i}@gmail.com").id for i in range(3)]

    assert service.set_status_many(db, [*ids[:2], 9999], "disabled") == 2

    states = {a.id: a.status for a in db.scalars(select(GmailAccount))}
    assert states == {ids[0]: "disabled", ids[1]: "disabled", ids[2]: "new"}


def test_set_status_many_refuses_an_unknown_status(db: Session, cipher: Cipher) -> None:
    account = make(db, cipher)

    with pytest.raises(GmailActionError, match="Trạng thái không hợp lệ"):
        service.set_status_many(db, [account.id], "lạ")


# ---------- import ----------


def test_import_adds_skips_duplicates_and_reports_bad_lines(db: Session, cipher: Cipher) -> None:
    make(db, cipher, email="co.san@gmail.com")
    text = "\n".join(
        [
            "moi.1@gmail.com|mat-khau-1",
            "moi.2@gmail.com:p|w",
            "CO.SAN@gmail.com|khac",  # stored already
            "moi.1@gmail.com|lan-hai",  # repeated in the paste
            "khong-phai-email|pw",
            "thieu.mat.khau@gmail.com",
        ]
    )

    result = service.import_accounts(db, cipher, text)

    assert (result.added, result.duplicates) == (2, 2)
    assert [(number, reason[:12]) for number, _line, reason in result.errors] == [
        (5, "Email không "),
        (6, "Thiếu mật kh"),
    ]
    added = {a.email: service.reveal(cipher, a).password for a in db.scalars(select(GmailAccount))}
    assert added["moi.1@gmail.com"] == "mat-khau-1"  # the first one wins, nothing is overwritten
    assert added["moi.2@gmail.com"] == "p|w"
    assert added["co.san@gmail.com"] == "mat-khau-1"


def test_import_encrypts_passwords_and_starts_as_active(db: Session, cipher: Cipher) -> None:
    service.import_accounts(db, cipher, "a@gmail.com|dung-ma-hoa")

    account = db.scalars(select(GmailAccount)).one()
    # D35: a pasted list starts as "Đang dùng" (D16 had "Chưa dùng")
    assert "dung-ma-hoa" not in account.password_encrypted and account.status == "active"


def test_import_over_the_line_limit_adds_nothing(db: Session, cipher: Cipher) -> None:
    text = "\n".join(f"u{i}@gmail.com|p" for i in range(5001))

    with pytest.raises(AccountLineError):
        service.import_accounts(db, cipher, text)

    assert db.scalar(select(GmailAccount)) is None


# ---------- 2FA code ----------


def test_current_code_follows_the_clock(
    db: Session, cipher: Cipher, monkeypatch: pytest.MonkeyPatch
) -> None:
    account = make(db, cipher, totp_secret=RFC_SECRET)
    monkeypatch.setattr(totp, "now", lambda: 59.0)

    assert service.current_code(cipher, account) == totp.TotpCode("287082", 1)


def test_current_code_is_none_without_a_key(db: Session, cipher: Cipher) -> None:
    assert service.current_code(cipher, make(db, cipher)) is None


# ---------- listing ----------


@pytest.fixture
def pool(db: Session, cipher: Cipher) -> None:
    make(db, cipher, email="mot@gmail.com", status="active", totp_secret=RFC_SECRET)
    make(db, cipher, email="hai@gmail.com", status="disabled", notes="Đã bị Google khóa")
    make(db, cipher, email="ba@congty.vn", recovery_email="khoiphuc@example.com")


def emails(db: Session, **filters: str) -> list[str]:
    return [a.email for a in service.list_accounts(db, GmailFilter(**filters)).items]


def test_list_is_newest_first(db: Session, pool: None) -> None:
    assert emails(db) == ["ba@congty.vn", "hai@gmail.com", "mot@gmail.com"]


def test_search_covers_email_recovery_email_and_notes_without_accents(
    db: Session, pool: None
) -> None:
    assert emails(db, q="congty") == ["ba@congty.vn"]
    assert emails(db, q="KHOIPHUC") == ["ba@congty.vn"]
    assert emails(db, q="da bi google khoa") == ["hai@gmail.com"]
    assert emails(db, q="khong co") == []


def test_search_treats_percent_and_underscore_literally(db: Session, pool: None) -> None:
    assert emails(db, q="%") == [] and emails(db, q="_") == []


def test_filter_by_status_and_by_having_a_2fa_key(db: Session, pool: None) -> None:
    assert emails(db, status="disabled") == ["hai@gmail.com"]
    assert emails(db, status="lạ") == emails(db)  # an unknown value filters nothing
    assert emails(db, totp="yes") == ["mot@gmail.com"]
    assert emails(db, totp="no") == ["ba@congty.vn", "hai@gmail.com"]
    assert emails(db, status="active", totp="no") == []


def test_filtered_ids_follow_the_same_filters(db: Session, pool: None) -> None:
    ids = service.filtered_ids(db, GmailFilter(totp="no"))

    assert [db.get(GmailAccount, i).email for i in ids] == ["hai@gmail.com", "ba@congty.vn"]  # type: ignore[union-attr]


def test_filter_params_round_trip() -> None:
    assert GmailFilter("a", "active", "yes").params() == {
        "q": "a",
        "status": "active",
        "totp": "yes",
    }


def test_exclude_ids_keeps_the_listed_accounts_out_of_a_search(app: FastAPI) -> None:
    first = add_account(app, "mot@gmail.com")
    second = add_account(app, "hai@gmail.com")
    third = add_account(app, "ba@gmail.com")

    with app.state.sessionmaker() as db:
        everything = service.filtered_ids(db, service.GmailFilter())
        without = service.filtered_ids(
            db, service.GmailFilter(exclude_ids=frozenset({first, third}))
        )
        searched = service.filtered_ids(
            db, service.GmailFilter(q="gmail", exclude_ids=frozenset({second}))
        )

    assert sorted(everything) == sorted([first, second, third])
    assert without == [second]
    assert sorted(searched) == sorted([first, third])


def test_get_accounts_returns_the_ones_that_exist_by_id(app: FastAPI) -> None:
    first = add_account(app, "mot@gmail.com")

    with app.state.sessionmaker() as db:
        found = service.get_accounts(db, [first, 999])

    assert list(found) == [first] and found[first].email == "mot@gmail.com"


# ---------- D38: the contract for muse-login ----------

COOKIE = "c_user=1; xs=2"


def test_untried_cookies_reads_the_pasted_cookie_while_it_is_untried(
    db: Session, cipher: Cipher
) -> None:
    account = make(db, cipher, cookie=COOKIE)

    seed = service.untried_cookies(cipher, account)

    assert [(c["name"], c["value"], c["domain"]) for c in seed] == [
        ("c_user", "1", ".facebook.com"),
        ("xs", "2", ".facebook.com"),
    ]


@pytest.mark.parametrize("state", ["used", "dead"])
def test_a_tried_cookie_is_not_offered_again(db: Session, cipher: Cipher, state: str) -> None:
    account = make(db, cipher, cookie=COOKIE)
    account.cookie_state = state
    db.commit()

    assert service.untried_cookies(cipher, account) == []


def test_no_cookie_or_an_unreadable_one_offers_nothing(db: Session, cipher: Cipher) -> None:
    bare = make(db, cipher, "tron@gmail.com")
    damaged = make(db, cipher, "hong@gmail.com", cookie=COOKIE)
    damaged.cookies_encrypted = "khong-giai-ma-duoc"
    db.commit()

    assert service.untried_cookies(cipher, bare) == []
    assert service.untried_cookies(cipher, damaged) == []


@pytest.mark.parametrize(("worked", "state"), [(True, "used"), (False, "dead")])
def test_record_cookie_try_keeps_the_outcome_and_the_time(
    db: Session, cipher: Cipher, monkeypatch: pytest.MonkeyPatch, worked: bool, state: str
) -> None:
    account = make(db, cipher, cookie=COOKIE)
    when = datetime(2026, 12, 26, 7, 30, tzinfo=UTC)
    monkeypatch.setattr(clock, "now", lambda: when)

    service.record_cookie_try(db, account.id, worked)

    db.refresh(account)
    assert account.cookie_state == state and account.cookie_tried_at == when
    assert service.untried_cookies(cipher, account) == []


def test_record_cookie_try_on_a_deleted_account_does_nothing(db: Session) -> None:
    service.record_cookie_try(db, 999, True)


# ----- D37: Meta holds a Gmail -----


@pytest.mark.parametrize("status", ["new", "active"])
def test_flag_verify_turns_a_usable_gmail_to_verify(app: FastAPI, status: str) -> None:
    gid = add_account(app, status=status)

    with app.state.sessionmaker() as db:
        assert service.flag_verify(db, gid) is True
    with app.state.sessionmaker() as db:
        assert db.get(GmailAccount, gid).status == "verify"  # type: ignore[union-attr]


@pytest.mark.parametrize("status", ["verify", "disabled"])
def test_flag_verify_leaves_a_status_a_person_chose(app: FastAPI, status: str) -> None:
    gid = add_account(app, status=status)

    with app.state.sessionmaker() as db:
        assert service.flag_verify(db, gid) is False
    with app.state.sessionmaker() as db:
        assert db.get(GmailAccount, gid).status == status  # type: ignore[union-attr]


def test_flag_verify_of_a_gmail_that_is_gone_does_nothing(app: FastAPI) -> None:
    with app.state.sessionmaker() as db:
        assert service.flag_verify(db, 999_999) is False
