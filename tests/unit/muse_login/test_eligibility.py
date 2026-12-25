"""muse-login T2: which Gmail can be used for Muse (assumption 1)."""

import pytest

from app.modules.muse_login.eligibility import Candidate, problem


def candidate(**values: object) -> Candidate:
    base: dict[str, object] = {
        "gmail_id": 1,
        "email": "a@gmail.com",
        "status": "active",
        "profile_id": 3,
        "profile_name": "P3",
        "profile_gmail_count": 1,
        "proxy_id": 9,
    }
    return Candidate(**(base | values))  # type: ignore[arg-type]


@pytest.mark.parametrize("status", ["new", "active"])
def test_new_and_active_gmail_in_a_one_gmail_profile_with_a_proxy_is_usable(status: str) -> None:
    assert problem(candidate(status=status)) is None


@pytest.mark.parametrize(("status", "label"), [("verify", "Cần xác minh"), ("disabled", "Bị khóa")])
def test_gmail_needing_verification_or_locked_is_refused(status: str, label: str) -> None:
    assert problem(candidate(status=status)) == (
        f'Gmail a@gmail.com đang ở trạng thái "{label}"; '
        'Muse chỉ dùng Gmail "Chưa dùng" hoặc "Đang dùng"'
    )


def test_gmail_without_a_profile_is_refused() -> None:
    assert problem(candidate(profile_id=None)) == "Gmail a@gmail.com chưa thuộc profile nào"


def test_profile_with_two_gmail_is_refused() -> None:
    assert problem(candidate(profile_gmail_count=2)) == (
        "Profile P3 có 2 Gmail; Muse cần mỗi profile 1 Gmail"
    )


def test_profile_without_a_proxy_is_refused() -> None:
    assert problem(candidate(proxy_id=None)) == "Profile P3 chưa có proxy: Muse chặn IP Việt Nam"


def test_a_proxy_shared_with_another_profile_is_fine() -> None:
    # the rule only looks at this profile's proxy; sharing it (D15) changes nothing
    assert problem(candidate(proxy_id=9)) is None
    assert problem(candidate(gmail_id=2, profile_id=4, profile_name="P4", proxy_id=9)) is None
