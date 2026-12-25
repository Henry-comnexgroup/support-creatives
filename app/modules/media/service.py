"""The media store's rules: receive a file, keep one copy per content, describe it for the UI.

A file is written to a temporary path while its SHA-256 is computed, and its first bytes decide
whether it is an image or a video at all. Only a complete, accepted file is renamed into place,
and only then is a row written, so neither a half file nor a row without a file can exist.
Other modules use `store_file`, `get_items`, `open_original` and `viewer_entry`.
"""

import contextlib
import errno
import hashlib
import os
import re
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any

from sqlalchemy import Select, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.config import Settings
from app.modules.identity import clock
from app.modules.media import naming, storage
from app.modules.media.models import SOURCES, MediaItem
from app.modules.media.sniff import HEAD_BYTES, Detected, detect, previewable
from app.pagination import Page, paginate
from app.text import search_key
from app.web.render import format_datetime

CHUNK = 1024 * 1024
NOT_MEDIA = "Chỉ nhận ảnh và video"


class NotMediaError(ValueError):
    def __init__(self) -> None:
        super().__init__(NOT_MEDIA)


class DiskFullError(OSError):
    def __init__(self, name: str) -> None:
        super().__init__(f"Ổ đĩa đầy, không lưu được {name}")


@dataclass(frozen=True, slots=True)
class StoreResult:
    item: MediaItem
    existed: bool


def _display_name(raw: str | None) -> str:
    name = re.split(r"[/\\]", raw or "")[-1].strip()
    return name or "tệp dán"


class _Receiver:
    """One upload on its way to disk: a temporary file, its hash and its first bytes."""

    def __init__(self, root: Path, name: str | None) -> None:
        self.path = storage.new_tmp_path(root)
        self.name = _display_name(name)
        self.size = 0
        self.detected: Detected | None = None
        self._file: IO[bytes] = self.path.open("wb")
        self._hasher = hashlib.sha256()
        self._head = bytearray()

    def inspect(self, chunk: bytes) -> None:
        """Refuse the upload as soon as there are enough first bytes to know what it is."""
        if self.detected is not None:
            return
        self._head += chunk[: HEAD_BYTES - len(self._head)]
        if len(self._head) >= HEAD_BYTES:
            self._decide()

    def _decide(self) -> Detected:
        detected = detect(bytes(self._head))
        if detected is None:
            raise NotMediaError
        self.detected = detected
        return detected

    def _write_raw(self, data: bytes) -> None:
        self._file.write(data)

    def write(self, data: bytes) -> None:
        self._hasher.update(data)
        try:
            self._write_raw(data)
        except OSError as exc:
            if exc.errno == errno.ENOSPC:
                raise DiskFullError(self.name) from exc
            raise
        self.size += len(data)

    def finish(self) -> tuple[str, Detected]:
        detected = self.detected or self._decide()  # files shorter than HEAD_BYTES decide here
        try:
            self._file.close()
        except OSError as exc:
            if exc.errno == errno.ENOSPC:
                raise DiskFullError(self.name) from exc
            raise
        return self._hasher.hexdigest(), detected

    def discard(self) -> None:
        with contextlib.suppress(OSError):
            self._file.close()
        self.path.unlink(missing_ok=True)


def _by_sha(db: Session, sha256: str) -> MediaItem | None:
    return db.scalars(select(MediaItem).where(MediaItem.sha256 == sha256)).first()


def _commit(
    db: Session,
    settings: Settings,
    receiver: _Receiver,
    original_name: str | None,
    source: str,
    created_by_id: int | None,
) -> StoreResult:
    sha, detected = receiver.finish()
    existing = _by_sha(db, sha)
    if existing is not None:
        receiver.discard()
        return StoreResult(existing, existed=True)
    target = storage.original_path(settings.data_dir, sha)
    target.parent.mkdir(parents=True, exist_ok=True)
    os.replace(receiver.path, target)
    name = storage.clean_name(original_name, detected.format, detected.kind, clock.now())
    item = MediaItem(
        sha256=sha,
        kind=detected.kind,
        format=detected.format,
        mime=detected.mime,
        original_name=name,
        name=name,
        name_key=search_key(name),
        size_bytes=receiver.size,
        source=source,
        created_by_id=created_by_id,
    )
    db.add(item)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        winner = _by_sha(db, sha)  # the same content committed by a request running alongside
        if winner is None:
            raise
        return StoreResult(winner, existed=True)
    return StoreResult(item, existed=False)


def _check_source(source: str) -> None:
    if source not in SOURCES:
        raise ValueError(f"Nguồn tệp không hợp lệ: {source}")


def store_file(
    db: Session,
    settings: Settings,
    stream: IO[bytes],
    original_name: str | None,
    source: str,
    created_by_id: int | None = None,
) -> StoreResult:
    """Store a file read from `stream`; the same content stored before returns that row."""
    _check_source(source)
    receiver = _Receiver(settings.data_dir, original_name)
    try:
        while chunk := stream.read(CHUNK):
            receiver.inspect(chunk)
            receiver.write(chunk)
        return _commit(db, settings, receiver, original_name, source, created_by_id)
    finally:
        receiver.discard()  # no-op once the file was renamed into place


async def store_upload(
    db: Session,
    settings: Settings,
    chunks: AsyncIterator[bytes],
    original_name: str | None,
    source: str,
    created_by_id: int | None = None,
) -> StoreResult:
    """`store_file` for a request body: disk writes run in the thread pool, in 1 MB blocks."""
    _check_source(source)
    receiver = _Receiver(settings.data_dir, original_name)
    buffer = bytearray()
    try:
        async for chunk in chunks:
            receiver.inspect(chunk)
            buffer += chunk
            if len(buffer) >= CHUNK:
                data = bytes(buffer)
                buffer.clear()
                await run_in_threadpool(receiver.write, data)
        if buffer:
            await run_in_threadpool(receiver.write, bytes(buffer))
        return await run_in_threadpool(
            _commit, db, settings, receiver, original_name, source, created_by_id
        )
    finally:
        receiver.discard()


def get_items(db: Session, ids: list[int]) -> dict[int, MediaItem]:
    if not ids:
        return {}
    return {item.id: item for item in db.scalars(select(MediaItem).where(MediaItem.id.in_(ids)))}


def get_item(db: Session, media_id: int) -> MediaItem | None:
    return db.get(MediaItem, media_id)


def open_original(settings: Settings, item: MediaItem) -> tuple[Path, str]:
    """The original file's path and MIME type, for a module that sends it on."""
    return storage.original_path(settings.data_dir, item.sha256), item.mime


def format_size(size: int) -> str:
    """1536 → "1,5 KB" (binary units, Vietnamese decimal comma)."""
    if size < 1024:
        return f"{size} B"
    value = float(size)
    for unit in ("KB", "MB", "GB", "TB"):
        value /= 1024
        if value < 1024 or unit == "TB":
            break
    return f"{value:.1f} {unit}".replace(".", ",")


def format_duration(ms: int | None) -> str:
    """10400 → "0:10"; an hour or more → "1:02:05"."""
    if ms is None:
        return ""
    seconds = ms // 1000
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def viewer_entry(item: MediaItem) -> dict[str, Any]:
    """What the thumbnail tile and the viewer need to know about one file."""
    base_name, extension = naming.split_name(item.name, item.format)
    return {
        "id": item.id,
        "kind": item.kind,
        "format": item.format,
        "previewable": previewable(item.format),
        "name": item.name,
        "base_name": base_name,
        "extension": extension,
        "original_name": item.original_name,
        "size_bytes": item.size_bytes,
        "size_label": format_size(item.size_bytes),
        "width": item.width,
        "height": item.height,
        "duration_ms": item.duration_ms,
        "duration_label": format_duration(item.duration_ms),
        "thumb_status": item.thumb_status,
        "thumb_url": f"/media/{item.id}/thumb",
        "file_url": f"/media/{item.id}/file",
        "download_url": f"/media/{item.id}/download",
        "created_at": item.created_at.isoformat(),
        "created_label": format_datetime(item.created_at),
    }


def rename_item(db: Session, item: MediaItem, raw_base: str) -> MediaItem:
    """Give a file a new name (D31), keeping its extension; `naming.MediaNameError` says why not."""
    name = naming.renamed(item.name, item.format, raw_base)
    item.name, item.name_key = name, search_key(name)
    db.commit()
    return item


MAX_THUMB_BYTES = 1024 * 1024
MAX_SIDE = 100_000
MAX_DURATION_MS = 7 * 24 * 3600 * 1000
THUMB_FORMATS = {"webp": "webp", "jpeg": "jpeg"}


class ThumbError(ValueError):
    """A thumbnail or its sizes that cannot be right (422)."""


class ThumbConflictError(ValueError):
    """The file already has a thumbnail, or was marked as not decodable (409)."""


def _check_pending(item: MediaItem) -> None:
    if item.thumb_status != "pending":
        raise ThumbConflictError("Tệp này đã có ảnh đại diện.")


def _check_size(value: int | None, label: str, *, low: int, high: int, required: bool) -> None:
    if value is None:
        if required:
            raise ThumbError(f"Thiếu {label}.")
        return
    if not low <= value <= high:
        raise ThumbError(f"{label.capitalize()} không hợp lệ.")


def store_thumb(
    db: Session,
    settings: Settings,
    item: MediaItem,
    content: bytes,
    width: int | None,
    height: int | None,
    duration_ms: int | None,
) -> MediaItem:
    """Keep the thumbnail a browser made, with the sizes it read (for display only)."""
    _check_pending(item)
    if len(content) > MAX_THUMB_BYTES:
        raise ThumbError("Ảnh đại diện lớn hơn 1 MB.")
    detected = detect(content[:HEAD_BYTES])
    if detected is None or detected.format not in THUMB_FORMATS:
        raise ThumbError("Ảnh đại diện phải là WebP hoặc JPEG.")
    _check_size(width, "chiều rộng", low=1, high=MAX_SIDE, required=True)
    _check_size(height, "chiều cao", low=1, high=MAX_SIDE, required=True)
    _check_size(duration_ms, "thời lượng", low=0, high=MAX_DURATION_MS, required=False)
    thumb_format = THUMB_FORMATS[detected.format]
    target = storage.thumb_path(settings.data_dir, item.sha256, thumb_format)
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = storage.new_tmp_path(settings.data_dir)
    partial.write_bytes(content)
    os.replace(partial, target)
    item.thumb_status = "ready"
    item.thumb_format = thumb_format
    item.width, item.height = width, height
    item.duration_ms = duration_ms if item.kind == "video" else None
    db.commit()
    return item


def mark_thumb_unsupported(db: Session, item: MediaItem) -> MediaItem:
    """The browser could not decode the file: show an icon instead of trying again forever."""
    _check_pending(item)
    item.thumb_status = "unsupported"
    db.commit()
    return item


def thumb_file(settings: Settings, item: MediaItem) -> Path | None:
    if item.thumb_status != "ready" or item.thumb_format is None:
        return None
    path = storage.thumb_path(settings.data_dir, item.sha256, item.thumb_format)
    return path if path.is_file() else None


def original_file(settings: Settings, item: MediaItem) -> Path | None:
    path = storage.original_path(settings.data_dir, item.sha256)
    return path if path.is_file() else None


PER_PAGE = 60
KIND_FILTERS = ("", "image", "video")


@dataclass(frozen=True, slots=True)
class MediaFilter:
    kind: str = ""
    q: str = ""

    @classmethod
    def parse(cls, kind: str = "", q: str = "") -> "MediaFilter":
        return cls(kind if kind in KIND_FILTERS else "", q.strip()[:200])

    def params(self) -> dict[str, str]:
        return {key: value for key, value in (("kind", self.kind), ("q", self.q)) if value}

    @property
    def active(self) -> bool:
        return bool(self.kind or self.q)


def _filtered(filters: MediaFilter) -> Select[tuple[MediaItem]]:
    stmt = select(MediaItem)
    if filters.kind:
        stmt = stmt.where(MediaItem.kind == filters.kind)
    if filters.q:
        stmt = stmt.where(MediaItem.name_key.contains(search_key(filters.q), autoescape=True))
    return stmt.order_by(MediaItem.created_at.desc(), MediaItem.id.desc())


def list_media(db: Session, filters: MediaFilter, page: int) -> Page:
    """One page of the store, newest first (60 tiles)."""
    return paginate(db, _filtered(filters), page, per_page=PER_PAGE)


def filtered_entries(db: Session, filters: MediaFilter) -> list[dict[str, Any]]:
    """Every file the filter finds, in the page's order: what the viewer walks through."""
    return [viewer_entry(item) for item in db.scalars(_filtered(filters))]


@dataclass(frozen=True, slots=True)
class StoreStats:
    count: int
    size_bytes: int

    @property
    def label(self) -> str:
        return f"{format_count(self.count)} tệp · {format_size(self.size_bytes)}"


def stats(db: Session) -> StoreStats:
    count, size = db.execute(
        select(func.count(MediaItem.id), func.coalesce(func.sum(MediaItem.size_bytes), 0))
    ).one()
    return StoreStats(count, size)


def format_count(value: int) -> str:
    """1234 → "1.234" (Vietnamese thousands separator)."""
    return f"{value:,}".replace(",", ".")
