"""Pages that belong to the shell itself."""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app.modules.profiles.permissions import PROFILES_VIEW
from app.web.render import render

router = APIRouter(include_in_schema=False)


@router.get("/", response_class=HTMLResponse)
def home(request: Request) -> Response:
    # Profiles are what people come here for; everyone else gets a pointer to the menu.
    if PROFILES_VIEW in getattr(request.state, "permissions", frozenset()):
        return RedirectResponse("/profiles", status_code=302)
    return render(request, "home.html")
