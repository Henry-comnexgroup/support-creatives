"""Fingerprints: make one (Camoucat), pack it for the database, read the summary off it.

A profile's fingerprint is made once, kept packed, and handed back unchanged every time the
browser opens: Camoucat derives the identity's per-profile noise from this very dict.
"""

import json
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from app.modules.profiles.models import OSES

# A fake screen above this is shrunk to the real one when the browser opens with a window,
# which would turn the profile into another machine (see SPEC-profiles, assumption 4).
MAX_WIDTH = 1920
MAX_HEIGHT = 1080

Generator = Callable[[str], dict[str, Any]]


def _camoucat(os: str) -> dict[str, Any]:
    from camoucat.fingerprints import Screen, generate_fingerprint  # heavy: loads the model

    return generate_fingerprint(os=os, screen=Screen(max_width=MAX_WIDTH, max_height=MAX_HEIGHT))


def generate(os: str, generator: Generator | None = None) -> dict[str, Any]:
    if os not in OSES:
        raise ValueError(f"Hệ điều hành không hợp lệ: {os}")
    return (generator or _camoucat)(os)


def pack(fp: dict[str, Any]) -> bytes:
    return zlib.compress(json.dumps(fp, ensure_ascii=False, separators=(",", ":")).encode(), 9)


def unpack(data: bytes) -> dict[str, Any]:
    return json.loads(zlib.decompress(data))


@dataclass(frozen=True, slots=True)
class Summary:
    user_agent: str
    platform: str
    screen_width: int | None
    screen_height: int | None
    cpu_cores: int | None
    gpu_renderer: str


def _section(fp: dict[str, Any], key: str) -> dict[str, Any]:
    value = fp.get(key)
    return value if isinstance(value, dict) else {}


def _text(value: object, limit: int) -> str:
    return value[:limit] if isinstance(value, str) else ""


def _number(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return None


def summarize(fp: dict[str, Any]) -> Summary:
    """What the list shows. Anything the fingerprint lacks comes out empty, never as an error."""
    navigator, screen = _section(fp, "navigator"), _section(fp, "screen")
    renderer = _section(fp, "gpu").get("renderer") or _section(fp, "gpuInfo").get(
        "unmaskedRenderer"
    )
    return Summary(
        user_agent=_text(navigator.get("userAgent"), 500),
        platform=_text(navigator.get("platform"), 50),
        screen_width=_number(screen.get("width")),
        screen_height=_number(screen.get("height")),
        cpu_cores=_number(navigator.get("hardwareConcurrency")),
        gpu_renderer=_text(renderer, 300),
    )
