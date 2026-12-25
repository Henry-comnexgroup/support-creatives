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
# How the recorder starts each kind of line (`json.dumps` defaults, `type` always first): a file
# without its `end` line is counted by these, without parsing every line of a file up to 200 MB.
_ENTRY_LINE = b'{"type": "entry"'
_FRAME_LINE = b'{"type": "ws_frame"'


@dataclass(frozen=True)
class SniffFile:
    name: str
    size: int
    started_at: str | None
    started_by: str | None
    stopped_at: str | None
    reason: str | None  # None while the file has no `end` line (app died, or still recording)
    entries: int
    ws_frames: int | None  # None for a version 1 file, which did not record frames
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


def _count(value: object, fallback: int) -> int:
    return value if isinstance(value, int) else fallback


def describe(path: Path) -> SniffFile:
    entry_lines = frame_lines = 0
    with path.open("rb") as handle:
        meta = _json_line(handle.readline()) or {}
        for line in handle:
            if line.startswith(_ENTRY_LINE):
                entry_lines += 1
            elif line.startswith(_FRAME_LINE):
                frame_lines += 1
    end = _json_line(_tail_line(path)) or {}
    if end.get("type") != "end":
        end = {}
    has_frames = _count(meta.get("version"), 1) >= 2
    return SniffFile(
        name=path.name,
        size=path.stat().st_size,
        started_at=meta.get("started_at"),
        started_by=meta.get("started_by"),
        stopped_at=end.get("stopped_at"),
        reason=end.get("reason"),
        entries=_count(end.get("entries"), entry_lines),
        ws_frames=_count(end.get("ws_frames"), frame_lines) if has_frames else None,
        dropped=_count(end.get("dropped"), 0),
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
