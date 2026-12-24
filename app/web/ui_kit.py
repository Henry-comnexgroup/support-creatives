"""/_ui: every shared component on one page. Not mounted when SC_ENV=prod."""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app.web.render import render

router = APIRouter(include_in_schema=False)


@router.get("/_ui", response_class=HTMLResponse)
def ui_kit(request: Request) -> HTMLResponse:
    return render(request, "ui_kit.html")
