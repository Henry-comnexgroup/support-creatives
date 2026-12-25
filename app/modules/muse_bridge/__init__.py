"""muse-bridge: send chat messages to tool-muse to make videos, and bring the videos back (D32).

SPEC-muse-bridge.md. The permission is declared on import; routes, the send handler and the
background worker are registered in later tasks.
"""

from fastapi import FastAPI

from app.modules.muse_bridge import permissions  # noqa: F401 - declares muse.use


def register(app: FastAPI) -> None:
    """Nothing to mount yet (B1): the module only brings its tables and permission."""
