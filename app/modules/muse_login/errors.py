"""What muse-login reports to its callers. The text is shown to people as it is."""


class MuseError(Exception):
    """Base of the module's errors; `str(error)` is the reason, in Vietnamese."""


class NotEligible(MuseError):  # noqa: N818 - the name the spec gives the contract
    """The Gmail misses one of the conditions for Muse (SPEC-muse-login, assumption 1)."""


class LoginFailed(MuseError):  # noqa: N818 - reads like the other two
    """The login did not end with a live Muse session."""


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
