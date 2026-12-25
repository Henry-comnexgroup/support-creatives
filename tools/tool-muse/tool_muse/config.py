"""Cấu hình tool-muse từ biến môi trường (SPEC-tool-muse.md, "Cấu hình"). Thay config.json của Seedance Studio Pro."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass

from .files import data_dir

BROWSERS = ("chrome", "chromium", "auto")


class ConfigError(RuntimeError):
    """Cấu hình thiếu hoặc sai: tool-muse không chạy và in đúng lý do."""


@dataclass(frozen=True, slots=True)
class Config:
    token: str
    host: str
    port: int
    data_dir: str
    parallel: int
    browser: str

    def engine_cfg(self) -> dict:
        """Cấu hình cho MuseEngine (tên khoá như config.json của bản gốc)."""
        return {"museParallel": self.parallel, "browser": self.browser, "headless": True, "hiddenMode": "offscreen"}


def _int(env: Mapping[str, str], name: str, default: int, low: int, high: int) -> int:
    raw = (env.get(name) or "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ConfigError(f"{name} phải là số nguyên ({low}-{high})") from None
    if not low <= value <= high:
        raise ConfigError(f"{name} phải từ {low} tới {high}")
    return value


def load_config(env: Mapping[str, str] | None = None) -> Config:
    env = os.environ if env is None else env
    token = (env.get("SC_TOOL_MUSE_TOKEN") or "").strip()
    if not token:
        raise ConfigError("Thiếu SC_TOOL_MUSE_TOKEN: đặt trong .env (uv run python -m app.tools.genkeys in một token mới)")
    if len(token) < 16:
        raise ConfigError("SC_TOOL_MUSE_TOKEN phải dài ít nhất 16 ký tự")
    browser = (env.get("TOOL_MUSE_BROWSER") or "chrome").strip().lower()
    if browser not in BROWSERS:
        raise ConfigError("TOOL_MUSE_BROWSER chỉ nhận chrome, chromium hoặc auto")
    return Config(
        token=token,
        host=(env.get("TOOL_MUSE_HOST") or "127.0.0.1").strip(),
        port=_int(env, "TOOL_MUSE_PORT", 8766, 1, 65535),
        data_dir=data_dir(),
        parallel=_int(env, "TOOL_MUSE_PARALLEL", 1, 1, 12),
        browser=browser,
    )
