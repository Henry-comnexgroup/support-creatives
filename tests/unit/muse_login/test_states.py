"""muse-login T2: state labels and the quota block."""

from datetime import UTC, datetime, timedelta

from app.modules.muse_login.states import is_blocked, state_label

NOW = datetime(2026, 12, 25, 7, 30, tzinfo=UTC)  # 14:30 in Vietnam


def test_labels_of_the_four_states() -> None:
    assert state_label("none") == "Chưa có cookie"
    assert state_label("live", NOW) == "Cookie sống (xuất lúc 25/12 14:30)"
    assert state_label("expired") == "Cookie hết hạn"
    assert state_label("login_failed", message="Sai mật khẩu") == "Đăng nhập lỗi: Sai mật khẩu"


def test_a_block_holds_until_its_time_then_ends_by_itself() -> None:
    until = NOW + timedelta(hours=1)

    assert is_blocked(until, NOW)
    assert not is_blocked(until, until)
    assert not is_blocked(until, until + timedelta(seconds=1))
    assert not is_blocked(None, NOW)
