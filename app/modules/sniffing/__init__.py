"""sniffing: record the requests and responses of a profile's open browser into a file."""

from fastapi import FastAPI

from app.modules.sniffing import permissions as permissions


def register(app: FastAPI) -> None:
    """Routes and the profile table additions come with the pages (T5, T6)."""
