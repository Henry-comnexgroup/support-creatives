"""Camoucat launch options built from a profile's launch spec."""

import os
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Protocol

from app.config import Settings
from app.modules.browser_runtime.launcher import LaunchError

X11_SOCKET_DIR = Path("/tmp/.X11-unix")  # noqa: S108 - the fixed X11 socket path, not a temp file
NO_DISPLAY = (
    "Chưa có màn hình cho chế độ có cửa sổ. Cấu hình WSLg theo README, "
    "hoặc đặt SC_BROWSER_HEADED=0 để chạy ngầm."
)
_LOCAL_DISPLAY = re.compile(r"^(?:unix)?:(\d+)(?:\.\d+)?$")


def display_problem(environ: Mapping[str, str], socket_dir: Path | None = None) -> str | None:
    """Why a headed browser cannot open here, or None.

    A local display (`:0`, `:0.0`, `unix:0`) also needs its socket `X<n>` in the X socket directory;
    a network display (`host:0`) does not.
    """
    display = environ.get("DISPLAY", "").strip()
    if not display:
        return NO_DISPLAY
    local = _LOCAL_DISPLAY.match(display)
    sockets = socket_dir if socket_dir is not None else X11_SOCKET_DIR
    if local is not None and not (sockets / f"X{local.group(1)}").exists():
        return NO_DISPLAY
    return None


class SpecLike(Protocol):
    """The part of profiles' LaunchSpec that `camoucat_options` reads."""

    @property
    def fingerprint(self) -> dict: ...

    @property
    def data_dir(self) -> Path: ...

    @property
    def proxy(self) -> dict | None: ...


def claims_linux(fp: dict) -> bool:
    """Whether the fingerprint presents a Linux machine (its `navigator.platform`)."""
    navigator = fp.get("navigator")
    platform = navigator.get("platform") if isinstance(navigator, dict) else None
    return isinstance(platform, str) and platform.startswith("Linux")


def camoucat_options(spec: SpecLike, exit_ip: str, settings: Settings) -> dict:
    """Options for Camoucat. `exit_ip` is the proxy's exit IP, or the machine's IP with no proxy.

    D37: "stream" opens with a window too, on the app's own virtual screen; the runtime adds that
    screen (`virtual_display`), so no `DISPLAY` is needed here.

    A Linux identity asks for stock canvas (`canvas_noise=False`, antidetect-audit choice B). The
    container draws with llvmpipe, which Camoucat has no record of (spike S1), so it would otherwise
    return random canvas readback, which reads as a privacy-hardened Firefox. On a machine whose GPU
    Camoucat knows, the identity still claims that GPU. Another OS keeps Camoucat's noise: stock
    canvas would show Linux text rendering under a Windows or macOS identity.
    """
    mode = settings.display_mode
    if mode == "window":
        problem = display_problem(os.environ)
        if problem is not None:
            raise LaunchError(problem)
    options: dict = {
        "persistent_context": True,
        "user_data_dir": str(spec.data_dir),
        "fingerprint": spec.fingerprint,
        "geoip": exit_ip,
        "headless": mode == "headless",
        "telemetry": False,
    }
    if spec.proxy is not None:
        options["proxy"] = spec.proxy
    if claims_linux(spec.fingerprint):
        options["canvas_noise"] = False
    return options
