"""muse-login: log a Gmail in to muse.ai on its profile's browser and keep its cookies (D32).

Also logs it out and resets its Muse agent. No screen and no permission of its own: other modules
call `service`.
"""

from fastapi import FastAPI


def register(app: FastAPI) -> None:
    """Load the model (the table is in migration 0012) and log the Gmail in after a person opens
    a profile. The hook takes the app, so registering it once per process serves every app."""
    from app.modules.browser_runtime import service as browser
    from app.modules.muse_login import models as models
    from app.modules.muse_login import service

    browser.register_after_open(service.run_after_open)
