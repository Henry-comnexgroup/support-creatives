"""sniffing: record the requests and responses of a profile's open browser into a file."""

from pathlib import Path

from fastapi import FastAPI
from jinja2 import FileSystemLoader

from app.modules.sniffing import permissions as permissions

TEMPLATES = Path(__file__).resolve().parent / "templates"
_extension_registered = False


def filesize(value: int | None) -> str:
    """12 B, 3,4 KB, 1,2 MB: Vietnamese decimal comma."""
    size = float(value or 0)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            text = f"{size:.0f}" if unit == "B" else f"{size:.1f}".replace(".", ",")
            return f"{text} {unit}"
        size /= 1024
    raise AssertionError("unreachable")


def register(app: FastAPI) -> None:
    """Add the "Sniff" column to the profile table and the /sniff routes."""
    from app.modules.browser_runtime import service as browser
    from app.modules.profiles import service as profiles
    from app.modules.sniffing import routes, service, store

    global _extension_registered
    if not _extension_registered:  # the templates hold no state: once per process is enough
        profiles.register_row_extension(
            profiles.RowExtension(
                header="Sniff",
                cell="sniffing/_cell.html",
                actions="sniffing/_actions.html",
                bulk="sniffing/_bulk.html",
            )
        )
        profiles.register_after_delete(
            lambda profile_id, settings: store.remove_profile_dir(settings.data_dir, profile_id)
        )
        _extension_registered = True

    def ask_before_close(profile_id: int) -> str | None:
        info = service.peek(app, profile_id)
        if info is not None and info.recording:
            return "Đang sniff: tắt trình duyệt sẽ dừng và lưu file. Tắt?"
        return None

    unregister = browser.register_close_note(ask_before_close)
    app.state.shutdown_hooks.append(unregister)
    env = app.state.templates.env
    env.loader.loaders.append(FileSystemLoader(TEMPLATES))
    env.filters["filesize"] = filesize
    env.globals.update(sniff_info=routes.sniff_info, sniff_recording_count=routes.recording_count)
    app.include_router(routes.router)
