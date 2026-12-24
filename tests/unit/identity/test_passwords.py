import pytest

from app.modules.identity.passwords import (
    TEMPORARY_ALPHABET,
    PasswordPolicyError,
    Passwords,
    check_policy,
    generate_temporary,
)


@pytest.fixture(scope="module")
def passwords() -> Passwords:
    return Passwords(fast=True)


def test_hash_is_argon2id_and_verifies(passwords: Passwords) -> None:
    hashed = passwords.hash("mat-khau-dai-hon-10")

    assert hashed.startswith("$argon2id$")
    assert passwords.verify("mat-khau-dai-hon-10", hashed)
    assert not passwords.verify("sai-mat-khau-roi", hashed)


def test_same_password_hashes_differently(passwords: Passwords) -> None:
    assert passwords.hash("mat-khau-dai-hon-10") != passwords.hash("mat-khau-dai-hon-10")


def test_malformed_hash_never_verifies(passwords: Passwords) -> None:
    assert not passwords.verify("bat-ky-mat-khau", "khong-phai-hash")


def test_dummy_verify_runs_and_always_fails(passwords: Passwords) -> None:
    assert passwords.dummy_verify("bat-ky-mat-khau") is False


def test_production_params_are_stronger_than_test_params() -> None:
    assert (
        Passwords(fast=False).hash("mat-khau-dai-hon-10").split("$")[3]
        != (Passwords(fast=True).hash("mat-khau-dai-hon-10").split("$")[3])
    )


@pytest.mark.parametrize(
    ("new", "current", "message"),
    [
        ("ngan", None, "ít nhất 10 ký tự"),
        ("x" * 129, None, "tối đa 128 ký tự"),
        ("An.Vo@Example.com", None, "trùng email"),
        ("mat-khau-cu-1234", "mat-khau-cu-1234", "khác mật khẩu hiện tại"),
    ],
)
def test_policy_rejects_bad_passwords(new: str, current: str | None, message: str) -> None:
    with pytest.raises(PasswordPolicyError, match=message):
        check_policy(new, email="an.vo@example.com", current=current)


def test_policy_accepts_a_long_plain_passphrase() -> None:
    check_policy("ngựa xanh ăn cỏ sớm", email="an.vo@example.com", current="mat-khau-cu-1234")


def test_temporary_passwords_are_16_unambiguous_characters_and_pass_the_policy() -> None:
    first, second = generate_temporary(), generate_temporary()

    assert first != second
    assert len(first) == 16
    assert set(first) <= set(TEMPORARY_ALPHABET)
    assert not set("0O1lI") & set(TEMPORARY_ALPHABET)
    check_policy(first, email="an.vo@example.com")
