import errno
import hashlib
import io
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import Settings
from app.modules.media import service, storage
from app.modules.media.models import MediaItem
from app.modules.media.service import DiskFullError, NotMediaError, store_file
from tests.conftest import MakeUser

PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR" + bytes(range(256)) * 40
WEBM = (
    b"\x1a\x45\xdf\xa3\x9f\x42\x86\x81\x01\x42\xf7\x81\x01\x42\xf2\x81\x04\x42\xf3\x81\x08"
    b"\x42\x82\x84webm\x42\x87\x81\x04\x42\x85\x81\x02" + b"\x00" * 3000
)


def count(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(MediaItem)) or 0


def tmp_files(settings: Settings) -> list[Path]:
    folder = storage.tmp_dir(settings.data_dir)
    return list(folder.iterdir()) if folder.is_dir() else []


def test_storing_an_image_writes_the_original_and_one_row(
    db: Session, settings: Settings, make_user: MakeUser
) -> None:
    user = make_user()

    result = store_file(
        db, settings, io.BytesIO(PNG), "Áo beige.png", source="upload", created_by_id=user.id
    )

    item = result.item
    assert result.existed is False
    assert item.sha256 == hashlib.sha256(PNG).hexdigest()
    assert (item.kind, item.format, item.mime) == ("image", "png", "image/png")
    assert item.size_bytes == len(PNG)
    assert item.original_name == "Áo beige.png"
    assert item.name_key == "ao beige.png"
    assert (item.thumb_status, item.source, item.created_by_id) == ("pending", "upload", user.id)
    assert storage.original_path(settings.data_dir, item.sha256).read_bytes() == PNG
    assert tmp_files(settings) == []


def test_a_file_read_in_many_small_chunks_is_stored_whole(db: Session, settings: Settings) -> None:
    class Trickle(io.BytesIO):
        def read(self, size: int | None = -1) -> bytes:
            return super().read(7)

    item = store_file(db, settings, Trickle(WEBM), "clip.webm", source="paste").item

    assert (item.kind, item.format) == ("video", "webm")
    assert storage.original_path(settings.data_dir, item.sha256).read_bytes() == WEBM


def test_the_same_content_twice_keeps_one_row_and_the_first_name(
    db: Session, settings: Settings
) -> None:
    first = store_file(db, settings, io.BytesIO(PNG), "lần đầu.png", source="upload")
    again = store_file(db, settings, io.BytesIO(PNG), "lần hai.png", source="paste")

    assert again.existed is True
    assert again.item.id == first.item.id
    assert again.item.original_name == "lần đầu.png"
    assert count(db) == 1
    assert tmp_files(settings) == []


def test_a_race_lost_at_insert_returns_the_winner_and_leaves_no_temporary_file(
    db: Session, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    winner = store_file(db, settings, io.BytesIO(PNG), "a.png", source="upload").item
    real_lookup = service._by_sha
    calls = iter([None])

    def lookup_misses_once(db: Session, sha256: str) -> MediaItem | None:
        # the second request looked before the first committed
        return next(calls, real_lookup(db, sha256))

    monkeypatch.setattr(service, "_by_sha", lookup_misses_once)

    result = store_file(db, settings, io.BytesIO(PNG), "b.png", source="upload")

    assert result.existed is True
    assert result.item.id == winner.id
    assert count(db) == 1
    assert tmp_files(settings) == []


@pytest.mark.parametrize(
    "content",
    [b"%PDF-1.7\n" + b"x" * 5000, b'<svg xmlns="http://www.w3.org/2000/svg"/>', b"", b"\xff\xd8"],
)
def test_anything_but_an_image_or_a_video_is_refused_without_leftovers(
    db: Session, settings: Settings, content: bytes
) -> None:
    with pytest.raises(NotMediaError) as caught:
        store_file(db, settings, io.BytesIO(content), "x.jpg", source="upload")

    assert str(caught.value) == "Chỉ nhận ảnh và video"
    assert count(db) == 0
    assert tmp_files(settings) == []


def test_a_full_disk_is_reported_and_leaves_no_half_file(
    db: Session, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_space(self: object, data: bytes) -> int:
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(service._Receiver, "_write_raw", no_space)

    with pytest.raises(DiskFullError) as caught:
        store_file(db, settings, io.BytesIO(PNG), "to.png", source="upload")

    assert str(caught.value) == "Ổ đĩa đầy, không lưu được to.png"
    assert count(db) == 0
    assert tmp_files(settings) == []


def test_a_stream_that_breaks_midway_leaves_nothing(db: Session, settings: Settings) -> None:
    class Broken(io.BytesIO):
        def read(self, size: int | None = -1) -> bytes:
            if self.tell() > 100:
                raise ConnectionResetError("client went away")
            return super().read(64)

    with pytest.raises(ConnectionResetError):
        store_file(db, settings, Broken(PNG), "a.png", source="upload")

    assert count(db) == 0
    assert tmp_files(settings) == []


def test_contract_helpers(db: Session, settings: Settings) -> None:
    image = store_file(db, settings, io.BytesIO(PNG), "a.png", source="upload").item
    video = store_file(db, settings, io.BytesIO(WEBM), "b.webm", source="demo").item

    found = service.get_items(db, [video.id, 999_999, image.id])
    path, mime = service.open_original(settings, video)

    assert found == {video.id: video, image.id: image}
    assert path.read_bytes() == WEBM
    assert mime == "video/webm"


def test_viewer_entry_describes_a_file_for_the_thumbnail_tile_and_the_viewer(
    db: Session, settings: Settings
) -> None:
    item = store_file(db, settings, io.BytesIO(WEBM), "clip quay.webm", source="upload").item
    item.width, item.height, item.duration_ms, item.thumb_status = 1080, 1920, 10_400, "ready"

    entry = service.viewer_entry(item)

    assert entry == {
        "id": item.id,
        "kind": "video",
        "format": "webm",
        "previewable": True,
        "name": "clip quay.webm",
        "base_name": "clip quay",
        "extension": ".webm",
        "original_name": "clip quay.webm",
        "type_id": None,
        "type_name": None,
        "source": "upload",
        "source_label": "Tải lên",
        "size_bytes": len(WEBM),
        "size_label": "3,0 KB",
        "width": 1080,
        "height": 1920,
        "duration_ms": 10_400,
        "duration_label": "0:10",
        "thumb_status": "ready",
        "thumb_url": f"/media/{item.id}/thumb",
        "file_url": f"/media/{item.id}/file",
        "download_url": f"/media/{item.id}/download",
        "created_at": item.created_at.isoformat(),
        "created_label": entry["created_label"],
    }
    assert entry["created_label"]


@pytest.mark.parametrize(
    ("size", "label"),
    [
        (0, "0 B"),
        (999, "999 B"),
        (1536, "1,5 KB"),
        (30 * 1024**2, "30,0 MB"),
        (int(12.34 * 1024**3), "12,3 GB"),
    ],
)
def test_sizes_are_written_the_vietnamese_way(size: int, label: str) -> None:
    assert service.format_size(size) == label


@pytest.mark.parametrize(
    ("ms", "label"),
    [(None, ""), (0, "0:00"), (10_400, "0:10"), (61_000, "1:01"), (3_725_000, "1:02:05")],
)
def test_durations_are_minutes_and_seconds(ms: int | None, label: str) -> None:
    assert service.format_duration(ms) == label


def test_leftover_temporary_files_are_removed_when_the_app_starts(settings: Settings) -> None:
    from app.main import create_app

    leftover = storage.new_tmp_path(settings.data_dir)
    leftover.write_bytes(b"half")

    create_app(settings)

    assert not leftover.exists()


def test_the_insert_failing_for_another_reason_is_not_swallowed(
    db: Session, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken_commit() -> None:
        raise IntegrityError("INSERT", {}, Exception("some other constraint"))

    monkeypatch.setattr(service, "_by_sha", lambda db, sha256: None)
    monkeypatch.setattr(db, "commit", broken_commit)

    with pytest.raises(IntegrityError):
        store_file(db, settings, io.BytesIO(PNG), "a.png", source="upload")
