"""What the runtime needs from a browser launcher; CamoucatLauncher (Task 5) implements it."""

from collections.abc import Callable
from typing import Protocol


class LaunchError(Exception):
    """A launch failure with a message for the user (Vietnamese).

    `secrets` (for example the proxy password) are masked in `str` and `repr`.
    """

    def __init__(self, message: str, *, secrets: list[str] | tuple[str, ...] = ()) -> None:
        for secret in secrets:
            if secret:
                message = message.replace(secret, "***")
        super().__init__(message)
        self.message = message

    def __str__(self) -> str:
        return self.message

    def __repr__(self) -> str:
        return f"LaunchError({self.message!r})"


class Handle(Protocol):
    """One open browser."""

    async def close(self) -> None: ...

    async def screenshot(self) -> bytes: ...

    def on_closed(self, callback: Callable[[], None]) -> None: ...

    def current_page_info(self) -> tuple[str, str]:
        """(url, title) of the current page."""
        ...


class Launcher(Protocol):
    """Opens browsers. `start` and `stop` bracket the runtime thread's life."""

    async def start(self) -> None: ...

    async def stop(self) -> None: ...

    async def launch(self, options: dict) -> Handle: ...
