"""What muse-login reports to its callers. The text is shown to people as it is."""


class MuseError(Exception):
    """Base of the module's errors; `str(error)` is the reason, in Vietnamese."""


class NotEligible(MuseError):  # noqa: N818 - the name the spec gives the contract
    """The Gmail misses one of the conditions for Muse (SPEC-muse-login, assumption 1)."""


class LoginFailed(MuseError):  # noqa: N818 - reads like the other two
    """The login did not end with a live Muse session."""


CHECKPOINT_TEXT = (
    'Meta bắt xác minh tài khoản ("Confirm you\'re human"); '
    "cần người làm tay trên trình duyệt của profile."
)
CODE_TEXT = "Meta đòi mã đăng nhập gửi về email; cần người làm tay trên trình duyệt của profile."
# D41 (N11): muse.ai answers the session "unavailable" and keeps the tab: Meta holds it all the same
UNAVAILABLE_TEXT = (
    "Meta đang giữ phiên Muse của Gmail này (muse.ai báo unavailable, không chuyển sang trang xác "
    "minh); cần người làm tay trên trình duyệt của profile."
)
CHECKPOINT_TEXTS = {
    "checkpoint": CHECKPOINT_TEXT,
    "code": CODE_TEXT,
    "unavailable": UNAVAILABLE_TEXT,
}
# Said when tool-muse finds the tab on auth.meta.com while sending: which page it is is not known
HELD_TEXT = (
    "Meta đang giữ tài khoản ở bước xác minh (auth.meta.com); "
    "cần người làm tay trên trình duyệt của profile."
)


class Checkpoint(LoginFailed):
    """Meta holds the account at a check only a person can pass (SPEC-amend-d37).

    `reason` is "checkpoint" (auth.meta.com/checkpoints/…, "Confirm you're human"), "code" (any
    other auth.meta.com page: the emailed code, the "Welcome to Muse" account chooser), or
    "unavailable" (D41: muse.ai answers the session "unavailable" for `timing.held` and keeps the
    tab).
    """

    def __init__(self, reason: str) -> None:
        if reason not in CHECKPOINT_TEXTS:
            raise ValueError(f"checkpoint reason must be one of {tuple(CHECKPOINT_TEXTS)}")
        super().__init__(CHECKPOINT_TEXTS[reason])
        self.reason = reason


class NotLoggedIn(MuseError):  # noqa: N818 - the name the spec gives the contract
    """Logout or reset asked for a Gmail whose browser is not logged in to Muse."""


class ActionFailed(MuseError):  # noqa: N818 - reads like LoginFailed
    """A logout or reset step did not go through (an element missing, a check that failed)."""


class UnknownErrorKind(MuseError):  # noqa: N818 - reads like NotEligible
    """`recover` was asked for an error kind that has no entry in `recovery.RECOVERIES`."""


class RecoveryFailed(MuseError):  # noqa: N818 - reads like ActionFailed
    """One step of a recovery did not go through; the steps after it did not run."""

    def __init__(self, step: str, reason: str, label: str | None = None) -> None:
        super().__init__(f"{label or step}: {reason}")
        self.step = step
        self.reason = reason
