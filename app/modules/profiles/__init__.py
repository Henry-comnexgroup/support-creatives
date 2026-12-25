"""profiles: browser profiles, each with a fixed fingerprint, one proxy and Gmail accounts."""

from fastapi import FastAPI

from app.modules.profiles import permissions as permissions
from app.modules.profiles import service


def register(app: FastAPI) -> None:
    service.register_usage_counters()
