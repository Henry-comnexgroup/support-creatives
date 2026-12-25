"""D31 file names and D30 type names: pure rules, no database."""

import pytest

from app.modules.media.naming import (
    MediaNameError,
    TypeNameError,
    normalize_type_name,
    renamed,
    split_name,
    type_key,
)


@pytest.mark.parametrize(
    ("name", "fmt", "expected"),
    [
        ("IMG_1234.jpg", "jpeg", ("IMG_1234", ".jpg")),
        ("áo.beige.mặt trước.PNG", "png", ("áo.beige.mặt trước", ".PNG")),
        ("clip.mp4", "mp4", ("clip", ".mp4")),
        ("không đuôi", "webp", ("không đuôi", ".webp")),
        (".hidden", "jpeg", (".hidden", ".jpg")),
        ("ten.quadaicaimotchutnua", "mov", ("ten.quadaicaimotchutnua", ".mov")),
    ],
)
def test_split_name_keeps_the_extension_apart(
    name: str, fmt: str, expected: tuple[str, str]
) -> None:
    assert split_name(name, fmt) == expected


def test_renamed_keeps_the_extension_and_trims() -> None:
    assert renamed("IMG_1234.jpg", "jpeg", "  Áo beige mặt trước  ") == "Áo beige mặt trước.jpg"


def test_renamed_drops_folders_and_control_characters() -> None:
    assert renamed("a.mp4", "mp4", "thư/mục\\tên\x00\x1f mới") == "thưmụctên mới.mp4"


@pytest.mark.parametrize("raw", ["", "   ", "\x00\x07", "/\\"])
def test_an_empty_name_is_refused(raw: str) -> None:
    with pytest.raises(MediaNameError, match="Tên tệp không được trống"):
        renamed("a.jpg", "jpeg", raw)


def test_a_name_longer_than_200_characters_is_refused() -> None:
    assert renamed("a.jpg", "jpeg", "x" * 200) == "x" * 200 + ".jpg"
    with pytest.raises(MediaNameError, match="200"):
        renamed("a.jpg", "jpeg", "x" * 201)


def test_type_names_are_trimmed_and_checked() -> None:
    assert normalize_type_name("  Mẫu áo  ") == "Mẫu áo"
    assert normalize_type_name("x" * 50) == "x" * 50
    for bad in ("", "   ", "x" * 51):
        with pytest.raises(TypeNameError):
            normalize_type_name(bad)


def test_type_keys_ignore_case_and_outer_spaces() -> None:
    assert type_key(" Mẫu ÁO ") == type_key("mẫu áo") == "mẫu áo"
