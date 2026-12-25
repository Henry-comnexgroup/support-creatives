"""The sniff files: the one place that touches them.

Every file is `<data dir>/sniffs/<profile id>/<YYYYmmdd-HHMMSS>.jsonl`. A name is checked against
a pattern and the final path is resolved, so a bad name or a link cannot lead outside the
profile's folder.
"""

import json
import re
import shutil
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

NAME_PATTERN = re.compile(r"\d{8}-\d{6}\.jsonl")
_TAIL_BYTES = 4096


@dataclass(frozen=True)
class SniffFile:
    name: str
    size: int
    started_at: str | None
    started_by: str | None
    stopped_at: str | None
    reason: str | None  # None while the file has no `end` line (app died, or still recording)
    entries: int
    dropped: int


def profile_dir(root: Path, profile_id: int) -> Path:
    return root / "sniffs" / str(int(profile_id))


def new_path(root: Path, profile_id: int, now: datetime) -> Path:
    """A fresh file path in the profile's folder (created). A taken name moves on one second."""
    folder = profile_dir(root, profile_id)
    folder.mkdir(parents=True, exist_ok=True)
    while True:
        path = folder / f"{now:%Y%m%d-%H%M%S}.jsonl"
        if not path.exists():
            return path
        now += timedelta(seconds=1)


def resolve(root: Path, profile_id: int, name: str) -> Path | None:
    """The existing file of this name; None for a bad name, a link leading out, or no such file."""
    if not NAME_PATTERN.fullmatch(name):
        return None
    folder = profile_dir(root, profile_id).resolve()
    path = (folder / name).resolve()
    if path.parent != folder or not path.is_file():
        return None
    return path


def _json_line(line: bytes) -> dict | None:
    try:
        value = json.loads(line)
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def _tail_line(path: Path) -> bytes:
    with path.open("rb") as handle:
        handle.seek(0, 2)
        handle.seek(max(0, handle.tell() - _TAIL_BYTES))
        lines = handle.read().splitlines()
    return lines[-1] if lines else b""


def describe(path: Path) -> SniffFile:
    with path.open("rb") as handle:
        meta = _json_line(handle.readline()) or {}
        lines = sum(1 for _ in handle)
    end = _json_line(_tail_line(path)) or {}
    if end.get("type") != "end":
        end = {}
    entries = end.get("entries")
    return SniffFile(
        name=path.name,
        size=path.stat().st_size,
        started_at=meta.get("started_at"),
        started_by=meta.get("started_by"),
        stopped_at=end.get("stopped_at"),
        reason=end.get("reason"),
        entries=entries if isinstance(entries, int) else lines,
        dropped=end.get("dropped", 0) if isinstance(end.get("dropped", 0), int) else 0,
    )


def list_files(root: Path, profile_id: int) -> list[SniffFile]:
    """The profile's files, newest first (names sort by time)."""
    folder = profile_dir(root, profile_id)
    if not folder.is_dir():
        return []
    paths = sorted(
        (p for p in folder.iterdir() if NAME_PATTERN.fullmatch(p.name) and p.is_file()),
        reverse=True,
    )
    return [describe(p) for p in paths]


def delete_file(root: Path, profile_id: int, name: str) -> bool:
    path = resolve(root, profile_id, name)
    if path is None:
        return False
    path.unlink()
    return True


def delete_all(root: Path, profile_id: int) -> int:
    """Delete every sniff file of the profile. Returns how many were deleted."""
    count = 0
    for item in list_files(root, profile_id):
        count += delete_file(root, profile_id, item.name)
    return count


def remove_profile_dir(root: Path, profile_id: int) -> bool:
    """Delete the folder with everything in it (the profile is gone). False when there was none."""
    folder = profile_dir(root, profile_id)
    if not folder.exists():
        return False
    shutil.rmtree(folder)
    return True
