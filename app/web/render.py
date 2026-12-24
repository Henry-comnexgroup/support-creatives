"""Template environment and the render() helper every route uses."""

import re
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime, timedelta, timezone
from functools import cache
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from fastapi import Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from jinja2 import ChoiceLoader, Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup

from app import __version__
from app.web import STATIC_DIR, TEMPLATES_DIR
from app.web.toast import COOKIE as TOAST_COOKIE
from app.web.toast import pop_toast

ICON_NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
LOCAL_TZ = timezone(timedelta(hours=7), "ICT")  # Vietnam: UTC+7 all year, no DST


def create_templates(extra_dirs: Iterable[Path] = ()) -> Jinja2Templates:
    loaders = [FileSystemLoader(TEMPLATES_DIR), *(FileSystemLoader(d) for d in extra_dirs)]
    env = Environment(
        loader=ChoiceLoader(loaders),
        autoescape=select_autoescape(["html", "xml"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.globals.update(icon=icon, static=static_url, url_with=url_with, app_version=__version__)
    env.filters["dt"] = format_datetime
    return Jinja2Templates(env=env)


def format_datetime(value: datetime | None) -> str:
    """dd/mm/yyyy HH:MM in Vietnam time; a dash when there is no value."""
    if value is None:
        return "—"
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(LOCAL_TZ).strftime("%d/%m/%Y %H:%M")


def url_with(base: str, params: Mapping[str, Any], **overrides: Any) -> str:
    """base?query with empty values (and page=1) dropped: url_with("/users", {"q": ""}, page=2)."""
    merged = {
        key: value
        for key, value in {**params, **overrides}.items()
        if value not in ("", None) and not (key == "page" and value == 1)
    }
    return f"{base}?{urlencode(merged)}" if merged else base


def static_url(path: str) -> str:
    """Relative URL with the app version, so a deploy busts browser caches."""
    return f"/static/{path}?v={__version__}"


@cache
def _icon_svg(name: str) -> str:
    if not ICON_NAME.match(name):
        raise ValueError(f"Tên icon không hợp lệ: {name!r}")
    raw = (STATIC_DIR / "icons" / f"{name}.svg").read_text(encoding="utf-8")
    svg = raw[raw.index("<svg") :]
    open_tag, rest = svg.split(">", 1)
    # Size and class come from CSS, but only on the root <svg>: inner <rect> keeps its own.
    open_tag = re.sub(r'\s(?:class|width|height)="[^"]*"', "", open_tag)
    return re.sub(r"\s+", " ", f"{open_tag}>{rest}").replace("> <", "><").strip()


def icon(name: str, cls: str = "ico") -> Markup:
    svg = _icon_svg(name).replace(
        "<svg", f'<svg class="{cls}" aria-hidden="true" focusable="false"', 1
    )
    return Markup(svg)  # noqa: S704 - bundled SVG files, name validated above


def render(
    request: Request,
    name: str,
    *,
    status_code: int = 200,
    headers: Mapping[str, str] | None = None,
    **context: Any,
) -> HTMLResponse:
    state = request.app.state
    toast, clear_toast = pop_toast(request)
    base_context: dict[str, Any] = {
        "settings": state.settings,
        "current_user": None,
        "csrf_token": "",
        "can": lambda _permission: False,
        "nav_can_see": None,
        "toast": toast,
    }
    for processor in getattr(state, "context_processors", ()):
        base_context.update(processor(request))
    base_context["nav_sections"] = state.nav.sections(
        request.url.path, can_see=base_context["nav_can_see"]
    )
    response = state.templates.TemplateResponse(
        request,
        name,
        {**base_context, **context},
        status_code=status_code,
        headers=dict(headers) if headers else None,
    )
    if clear_toast:
        response.delete_cookie(TOAST_COOKIE, path="/")
    return response
