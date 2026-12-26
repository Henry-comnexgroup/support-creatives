"""muse-recovery T1: the table of error kinds and steps."""

import pytest

from app.modules.muse_login import recovery
from app.modules.muse_login.errors import RecoveryFailed, UnknownErrorKind


def test_muse_session_broken_is_reset_logout_clear_cookies_login() -> None:
    assert recovery.steps_for("muse_session_broken") == (
        "reset_agent",
        "logout",
        "clear_browser_cookies",
        "login",
    )


def test_every_step_of_every_kind_has_a_label() -> None:
    for kind, steps in recovery.RECOVERIES.items():
        assert steps, kind
        assert set(steps) <= set(recovery.STEPS), kind


def test_an_unknown_kind_is_refused_with_the_known_ones() -> None:
    with pytest.raises(UnknownErrorKind, match="muse_session_broken"):
        recovery.steps_for("khong-co")


def test_recovery_failed_names_the_step_and_reads_with_its_label() -> None:
    error = RecoveryFailed("logout", "Không thấy logout.logout", "đăng xuất")

    assert (error.step, error.reason) == ("logout", "Không thấy logout.logout")
    assert str(error) == "đăng xuất: Không thấy logout.logout"
