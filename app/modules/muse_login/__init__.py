"""muse-login: log a Gmail in to muse.ai on its profile's browser and keep its cookies (D32).

Also logs it out and resets its Muse agent. No screen and no permission of its own: other modules
call `service`.
"""

from fastapi import FastAPI


def register(app: FastAPI) -> None:
    """Load the model (the table is in migration 0012)."""
    from app.modules.muse_login import models as models
