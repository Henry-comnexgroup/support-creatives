"""Open and close a profile's browser: the steps before a launch, and the delete guard.

`prepare` runs on the runtime's own loop: database work goes through `asyncio.to_thread`, one
fresh `Session` each time, so the loop is never blocked. The proxy password and the launch options
are never logged.
"""

import asyncio
import contextlib
import logging
import threading
from collections.abc import Callable
from typing import Any

from fastapi import FastAPI

from app.modules.browser_runtime import resources
from app.modules.browser_runtime.display import StreamDisplays
from app.modules.browser_runtime.launcher import Launcher, LaunchError
from app.modules.browser_runtime.options import camoucat_options
from app.modules.browser_runtime.runtime import BrowserRuntime, PreparedOpen
from app.modules.browser_runtime.runtime import ProfileClosed as ProfileClosed  # for modules (D20)
from app.modules.browser_runtime.runtime import ProfileNotRunning as ProfileNotRunning
from app.modules.profiles import service as profiles
from app.modules.proxies import service as proxies
from app.modules.proxies.checker import CheckResult, check
from app.modules.proxies.geoip import locale_for

BUSY_REASON = "Đang mở trình duyệt, tắt trước"
NO_REAL_IP = "Không mở trình duyệt để tránh lộ IP thật."
PROFILE_GONE = "Profile không còn"
_BUSY_STATES = ("starting", "running", "stopping")
_create_lock = threading.Lock()
_extension_registered = False
_close_notes: list[Callable[[int], str | None]] = []
AfterOpen = Callable[[FastAPI, int], None]
_after_open: list[AfterOpen] = []

logger = logging.getLogger(__name__)


def _default_launcher() -> Launcher:
    from app.modules.browser_runtime.launcher import CamoucatLauncher

    return CamoucatLauncher()


def runtime_of(app: FastAPI) -> BrowserRuntime:
    """The app's runtime. Created (and its thread started) on first use, stopped at shutdown.

    Tests choose the launcher with `app.state.browser_launcher_factory` (a no-argument callable).
    """
    with _create_lock:
        runtime = getattr(app.state, "browser_runtime", None)
        if runtime is None:
            settings = app.state.settings
            factory = getattr(app.state, "browser_launcher_factory", None) or _default_launcher
            runtime = BrowserRuntime(
                factory(),
                settings.browser_launch_concurrency,
                settings.browser_launch_timeout,
                settings.display_mode,
                _displays(app) if settings.display_mode == "stream" else None,
            )
            runtime.start()
            app.state.browser_runtime = runtime
            app.state.shutdown_hooks.append(runtime.shutdown)
        return runtime


def _displays(app: FastAPI) -> StreamDisplays:
    """D37: the virtual screens of "stream". Tests choose them with
    `app.state.stream_displays_factory` (a no-argument callable)."""
    factory = getattr(app.state, "stream_displays_factory", None) or StreamDisplays
    return factory()


def _existing_runtime(app: FastAPI) -> BrowserRuntime | None:
    return getattr(app.state, "browser_runtime", None)


# ----- open -----


def _load(app: FastAPI, profile_id: int) -> tuple[Any, str | None]:
    """Profile → resources → launch spec → proxy url, all in one short session."""
    state = app.state
    with state.sessionmaker() as db:
        profile = profiles.get_profile(db, profile_id)
        if profile is None:
            raise LaunchError(PROFILE_GONE)
        if problem := resources.check(state.settings, state.settings.data_dir):
            raise LaunchError(problem)
        spec = profiles.launch_spec(db, state.cipher, state.settings, profile)
        if spec.proxy_id is None:
            return spec, None
        proxy = proxies.get_proxy(db, spec.proxy_id)
        if proxy is None:  # never fall back to the machine's IP
            raise LaunchError(f"Proxy của profile không còn. {NO_REAL_IP}")
        return spec, proxies.proxy_url(proxy, state.cipher)


def _save_proxy_result(app: FastAPI, proxy_id: int, result: CheckResult) -> None:
    with app.state.sessionmaker() as db:
        proxy = proxies.get_proxy(db, proxy_id)
        if proxy is not None:  # deleted meanwhile
            proxies.apply_check_result(db, proxy, result)


async def _prepare(app: FastAPI, profile_id: int) -> PreparedOpen:
    state = app.state
    settings = state.settings
    spec, url = await asyncio.to_thread(_load, app, profile_id)
    direct = url is None
    result = await check(
        url,
        url=settings.proxy_check_url,
        timeout=settings.proxy_check_timeout,
        geoip=state.geoip,
    )
    secrets = [(spec.proxy or {}).get("password", "")]
    if not direct:
        await asyncio.to_thread(_save_proxy_result, app, spec.proxy_id, result)
        if not result.ok:
            raise LaunchError(
                f"Proxy lỗi: {result.error}. {NO_REAL_IP}",
                secrets=secrets,
            )
    elif not result.ok:
        raise LaunchError(f"Không tra được IP của máy: {result.error}")
    options = camoucat_options(spec, result.exit_ip or "", settings)
    # antidetect-audit F4: Camoucat draws the exit's language at every launch (es-US one time in
    # ten for the US); one fixed language keeps the profile the same person
    if locale := locale_for(result.country_code):
        options["locale"] = locale
    return PreparedOpen(options=options, direct=direct)


def open_profile(app: FastAPI, profile_id: int, actor: str | None) -> bool:
    """Start opening in the background. False when the profile is already open or opening."""

    async def prepare() -> PreparedOpen:
        return await _prepare(app, profile_id)

    async def on_opened() -> None:
        await asyncio.to_thread(_mark_opened, app, profile_id)

    queued = runtime_of(app).submit_open(profile_id, actor, prepare, on_opened)
    if queued and actor is not None:  # a person opened it; a module opening it runs no hook
        _start_login(app, profile_id)
    return queued


def register_after_open(hook: AfterOpen) -> Callable[[], None]:
    """A module runs `hook(app, profile_id)` after a person opens a profile (muse-login logs its
    Gmail in). The hook gets the app, so one registration per process serves every app."""
    if hook not in _after_open:
        _after_open.append(hook)

    def unregister() -> None:
        with contextlib.suppress(ValueError):
            _after_open.remove(hook)

    return unregister


def _start_login(app: FastAPI, profile_id: int) -> None:
    """Run the after-open hooks once the open is queued. Their own thread: waiting for the browser
    would block the caller, and a failed login must never fail the open."""
    hooks = list(_after_open)
    if not hooks:
        return

    def run() -> None:
        for hook in hooks:
            try:
                hook(app, profile_id)
            except Exception:  # a hook is meant not to raise; never let one end the thread
                logger.exception("After-open hook for profile %s failed", profile_id)

    threading.Thread(target=run, name=f"login-{profile_id}", daemon=True).start()


def _mark_opened(app: FastAPI, profile_id: int) -> None:
    with app.state.sessionmaker() as db:
        profiles.mark_opened(db, profile_id)


# ----- close -----


def close_profile(app: FastAPI, profile_id: int) -> bool:
    """Start closing. False when there is nothing running to close."""
    runtime = _existing_runtime(app)
    return runtime.submit_close(profile_id) if runtime is not None else False


# ----- delete guard -----


def register_guard(app: FastAPI) -> None:
    """Make profiles refuse to delete or regenerate an open profile; undone at shutdown."""

    def guard(profile_id: int) -> str | None:
        runtime = _existing_runtime(app)
        state = runtime.status(profile_id) if runtime is not None else None
        return BUSY_REASON if state is not None and state.state in _BUSY_STATES else None

    unregister = profiles.register_delete_guard(guard)

    def remove_guard() -> None:
        with contextlib.suppress(ValueError):  # hooks may run twice in tests
            unregister()

    app.state.shutdown_hooks.append(remove_guard)


# ----- other modules' say before a close -----


def register_close_note(note: Callable[[int], str | None]) -> Callable[[], None]:
    """A module asks for a confirmation text before the browser of a profile is closed."""
    _close_notes.append(note)

    def unregister() -> None:
        with contextlib.suppress(ValueError):  # hooks may run twice in tests
            _close_notes.remove(note)

    return unregister


def close_note(profile_id: int) -> str | None:
    for note in _close_notes:
        text = note(profile_id)
        if text:
            return text
    return None


# ----- profile table column -----


def register_row_extension_once() -> None:
    """Add the "Trình duyệt" column. The templates hold no state, so one registration per process
    serves every app (a test run creates many; each would otherwise add another column)."""
    global _extension_registered
    if _extension_registered:
        return
    profiles.register_row_extension(
        profiles.RowExtension(
            header="Trình duyệt",
            cell="runtime/_cell.html",
            actions="runtime/_actions.html",
            bulk="runtime/_bulk.html",
        )
    )
    _extension_registered = True
