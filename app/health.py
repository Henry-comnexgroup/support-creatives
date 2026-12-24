"""GET /healthz: liveness + database check for Docker healthchecks and the bench."""

import logging

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app import __version__

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/healthz", include_in_schema=False)
def healthz(request: Request) -> JSONResponse:
    try:
        with request.app.state.engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        database_ok = True
    except SQLAlchemyError:
        logger.exception("Health check: database unavailable")
        database_ok = False
    state = "ok" if database_ok else "error"
    return JSONResponse(
        {"status": state, "db": state, "version": __version__},
        status_code=200 if database_ok else 503,
        headers={"Cache-Control": "no-store"},
    )
