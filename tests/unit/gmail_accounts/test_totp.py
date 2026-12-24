import pytest

from app.modules.gmail_accounts import totp
from app.modules.gmail_accounts.totp import TotpSecretError

RFC_SECRET = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"  # RFC 6238 test key "12345678901234567890"


@pytest.mark.parametrize(
    ("at", "expected"),
    [(59, "287082"), (1111111109, "081804"), (1111111111, "050471"), (2000000000, "279037")],
)
def test_rfc_6238_sha1_vectors(at: int, expected: str) -> None:
    assert totp.code(RFC_SECRET, at) == expected


def test_code_keeps_leading_zeros() -> None:
    assert len(totp.code(RFC_SECRET, 1111111109)) == 6


@pytest.mark.parametrize(
    ("at", "left"), [(0, 30), (1, 29), (29, 1), (30, 30), (59, 1), (60, 30), (59.9, 1)]
)
def test_seconds_left_in_the_period(at: float, left: int) -> None:
    assert totp.seconds_left(at) == left


def test_current_gives_the_code_and_its_remaining_seconds() -> None:
    assert totp.current(RFC_SECRET, 59) == totp.TotpCode("287082", 1)


def test_default_time_is_read_through_now(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(totp, "now", lambda: 59.0)

    assert totp.current(RFC_SECRET) == totp.TotpCode("287082", 1)


@pytest.mark.parametrize(
    "typed",
    [
        "gezd gnbv gy3t qojq gezd gnbv gy3t qojq",
        "  GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ  ",
        "gezd-gnbv-gy3t-qojq-gezd-gnbv-gy3t-qojq",
        "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ====",
    ],
)
def test_normalize_accepts_how_people_copy_keys(typed: str) -> None:
    assert totp.normalize(typed) == RFC_SECRET
    assert totp.code(totp.normalize(typed), 59) == "287082"


@pytest.mark.parametrize("typed", ["", "   ", "ABC1DEF", "GEZD!GNBV", "mật khẩu", "A", "ABC"])
def test_normalize_rejects_what_is_not_a_key(typed: str) -> None:
    with pytest.raises(TotpSecretError):
        totp.normalize(typed)
