"""Where the media files live: the one place that builds their paths.

Originals:  <data dir>/media/originals/<first two characters of sha256>/<sha256>
Thumbnails: <data dir>/media/thumbs/<first two characters>/<sha256>.<webp|jpg>
Uploads in progress: <data dir>/media/tmp/<random>, renamed into place once complete.

A sha256 is checked before it becomes a path, and every path is resolved and kept inside
`<data dir>/media`, so nothing a client sends can lead elsewhere.
"""

import re
import unicodedata
import uuid
from datetime import datetime
from pathlib import Path

from app.modules.media.sniff import EXTENSION
from app.web.render import LOCAL_TZ

SHA_PATTERN = re.compile(r"[0-9a-f]{64}")
THUMB_EXTENSION = {"webp": "webp", "jpeg": "jpg"}
MAX_NAME = 255
PASTED_PREFIX = {"image": "anh-dan", "video": "video-dan"}


class StorageError(ValueError):
    """A sha256 or a path that is not a media file."""


def media_root(root: Path) -> Path:
    return (root / "media").resolve()


def _inside(base: Path, *parts: str) -> Path:
    path = base.joinpath(*parts).resolve()
    if not path.is_relative_to(base):
        raise StorageError("Đường dẫn nằm ngoài kho media.")
    return path


def _check_sha(sha256: str) -> str:
    if not SHA_PATTERN.fullmatch(sha256):
        raise StorageError("Mã sha256 phải gồm 64 ký tự thập lục phân viết thường.")
    return sha256


def original_path(root: Path, sha256: str) -> Path:
    sha = _check_sha(sha256)
    return _inside(media_root(root), "originals", sha[:2], sha)


def thumb_path(root: Path, sha256: str, thumb_format: str) -> Path:
    sha = _check_sha(sha256)
    if thumb_format not in THUMB_EXTENSION:
        raise StorageError("Ảnh đại diện chỉ là WebP hoặc JPEG.")
    return _inside(media_root(root), "thumbs", sha[:2], f"{sha}.{THUMB_EXTENSION[thumb_format]}")


def tmp_dir(root: Path) -> Path:
    return _inside(media_root(root), "tmp")


def new_tmp_path(root: Path) -> Path:
    folder = tmp_dir(root)
    folder.mkdir(parents=True, exist_ok=True)
    return folder / uuid.uuid4().hex


def cleanup_tmp(root: Path) -> int:
    """Delete uploads left half-written by a crash. Returns how many files went."""
    folder = tmp_dir(root)
    if not folder.is_dir():
        return 0
    removed = 0
    for path in folder.iterdir():
        if path.is_file():
            path.unlink(missing_ok=True)
            removed += 1
    return removed


def clean_name(raw: str | None, fmt: str, kind: str, now: datetime) -> str:
    """The name a download gets: the user's file name without folders or control characters.

    A pasted file has no name, so it gets "anh-dan-YYYYmmdd-HHMMSS.<ext>" (Vietnam time).
    A name without an extension gets the one of its detected format.
    """
    name = unicodedata.normalize("NFC", raw or "")
    name = re.split(r"[/\\]", name)[-1]
    name = "".join(c for c in name if unicodedata.category(c) != "Cc").strip()
    ext = EXTENSION[fmt]
    if not name.strip("."):
        stamp = now.astimezone(LOCAL_TZ).strftime("%Y%m%d-%H%M%S")
        return f"{PASTED_PREFIX.get(kind, 'tep-dan')}-{stamp}.{ext}"
    stem, dot, suffix = name.rpartition(".")
    if not dot or not stem or len(suffix) > 10:
        stem, suffix = name, ext
    return f"{stem[: MAX_NAME - len(suffix) - 1]}.{suffix}"
