"""Camoucat launch options built from a profile's launch spec."""

import os
from pathlib import Path
from typing import Protocol

from app.config import Settings
from app.modules.browser_runtime.launcher import LaunchError


class SpecLike(Protocol):
    """The part of profiles' LaunchSpec that `camoucat_options` reads."""

    @property
    def fingerprint(self) -> dict: ...

    @property
    def data_dir(self) -> Path: ...

    @property
    def proxy(self) -> dict | None: ...


def camoucat_options(spec: SpecLike, exit_ip: str, settings: Settings) -> dict:
    """Options for Camoucat. `exit_ip` is the proxy's exit IP, or the machine's IP with no proxy."""
    if settings.browser_headed and not os.environ.get("DISPLAY"):
        raise LaunchError("Đã bật chế độ có cửa sổ nhưng container không có màn hình (DISPLAY)")
    options: dict = {
        "persistent_context": True,
        "user_data_dir": str(spec.data_dir),
        "fingerprint": spec.fingerprint,
        "geoip": exit_ip,
        "headless": not settings.browser_headed,
        "telemetry": False,
    }
    if spec.proxy is not None:
        options["proxy"] = spec.proxy
    return options
