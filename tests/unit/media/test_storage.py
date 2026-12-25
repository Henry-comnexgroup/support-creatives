from datetime import UTC, datetime
from pathlib import Path

import pytest

from app.modules.media import storage
from app.modules.media.storage import StorageError, clean_name

SHA = "ab" + "0123456789abcdef" * 3 + "0123456789abcd"


def test_sha_is_64_lowercase_hex() -> None:
    assert len(SHA) == 64


def test_an_original_sits_under_media_originals_split_by_its_first_two_characters(
    tmp_path: Path,
) -> None:
    path = storage.original_path(tmp_path, SHA)

    assert path == (tmp_path / "media" / "originals" / "ab" / SHA).resolve()


@pytest.mark.parametrize(("thumb_format", "ext"), [("webp", "webp"), ("jpeg", "jpg")])
def test_a_thumbnail_sits_under_media_thumbs(tmp_path: Path, thumb_format: str, ext: str) -> None:
    path = storage.thumb_path(tmp_path, SHA, thumb_format)

    assert path == (tmp_path / "media" / "thumbs" / "ab" / f"{SHA}.{ext}").resolve()


def test_a_thumbnail_format_other_than_webp_or_jpeg_is_refused(tmp_path: Path) -> None:
    with pytest.raises(StorageError):
        storage.thumb_path(tmp_path, SHA, "png")


@pytest.mark.parametrize(
    "sha",
    [
        "",
        "..",
        "../" + SHA[3:],
        SHA.upper(),
        SHA[:-1],
        SHA + "0",
        "g" * 64,
        "ab/" + SHA[3:],
        "ab\\" + SHA[3:],
    ],
)
def test_a_bad_sha_never_becomes_a_path(tmp_path: Path, sha: str) -> None:
    with pytest.raises(StorageError):
        storage.original_path(tmp_path, sha)
    with pytest.raises(StorageError):
        storage.thumb_path(tmp_path, sha, "webp")


def test_temporary_files_get_unique_names_inside_media_tmp(tmp_path: Path) -> None:
    paths = {storage.new_tmp_path(tmp_path) for _ in range(20)}

    assert len(paths) == 20
    assert all(path.parent == (tmp_path / "media" / "tmp").resolve() for path in paths)
    assert all(path.parent.is_dir() for path in paths)


def test_cleanup_removes_every_leftover_temporary_file(tmp_path: Path) -> None:
    for _ in range(3):
        storage.new_tmp_path(tmp_path).write_bytes(b"half an upload")
    kept = storage.original_path(tmp_path, SHA)
    kept.parent.mkdir(parents=True)
    kept.write_bytes(b"done")

    assert storage.cleanup_tmp(tmp_path) == 3
    assert list((tmp_path / "media" / "tmp").iterdir()) == []
    assert kept.read_bytes() == b"done"


def test_cleanup_without_a_tmp_folder_does_nothing(tmp_path: Path) -> None:
    assert storage.cleanup_tmp(tmp_path) == 0


NOW = datetime(2026, 12, 25, 2, 21, 5, tzinfo=UTC)  # 09:21:05 in Vietnam


@pytest.mark.parametrize(
    ("raw", "fmt", "kind", "expected"),
    [
        ("áo beige.jpg", "jpeg", "image", "áo beige.jpg"),
        ("  video final.mp4  ", "mp4", "video", "video final.mp4"),
        ("C:\\Users\\a\\Desktop\\anh.png", "png", "image", "anh.png"),
        ("../../etc/passwd.png", "png", "image", "passwd.png"),
        ("ten\x00la\x1f.png", "png", "image", "tenla.png"),
        ("a\u0301o.jpg", "jpeg", "image", "\u00e1o.jpg"),  # macOS sends decomposed accents
        ("khong-co-duoi", "webm", "video", "khong-co-duoi.webm"),
        ("photo.JPG", "png", "image", "photo.JPG"),  # keep what the user named it
        (None, "png", "image", "anh-dan-20261225-092105.png"),
        ("", "jpeg", "image", "anh-dan-20261225-092105.jpg"),
        ("image.png", "png", "image", "image.png"),
        ("...", "mp4", "video", "video-dan-20261225-092105.mp4"),
        ("/", "gif", "image", "anh-dan-20261225-092105.gif"),
    ],
)
def test_original_names_are_cleaned(raw: str | None, fmt: str, kind: str, expected: str) -> None:
    assert clean_name(raw, fmt, kind, NOW) == expected


def test_a_long_name_is_cut_to_255_characters_keeping_its_extension() -> None:
    name = clean_name("ả" * 400 + ".webm", "webm", "video", NOW)

    assert len(name) == 255
    assert name.endswith(".webm")
