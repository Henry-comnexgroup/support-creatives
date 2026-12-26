import os
import re
from pathlib import Path

import pytest

from app.modules.profiles import storage
from app.modules.profiles.storage import StorageError

KEY = "0123456789abcdef0123456789abcdef"


def test_new_keys_are_32_hex_characters_and_different() -> None:
    keys = {storage.new_key() for _ in range(50)}

    assert len(keys) == 50
    assert all(re.fullmatch(r"[0-9a-f]{32}", key) for key in keys)


def test_a_data_dir_always_sits_inside_root_profiles(tmp_path: Path) -> None:
    path = storage.data_dir(tmp_path, KEY)

    assert path == (tmp_path / "profiles" / KEY).resolve()
    assert path.parent == (tmp_path / "profiles").resolve()


@pytest.mark.parametrize(
    "key",
    [
        "..",
        "../" + KEY,
        "/etc/passwd",
        "C:\\Windows",
        KEY.upper(),
        KEY[:-1],
        KEY + "0",
        "",
        "a/b" + KEY[3:],
        "..\\" + KEY[3:],
        "g" * 32,
    ],
)
def test_a_key_that_is_not_32_lower_case_hex_is_refused(tmp_path: Path, key: str) -> None:
    with pytest.raises(StorageError):
        storage.data_dir(tmp_path, key)


def test_ensure_creates_the_folder_and_can_be_repeated(tmp_path: Path) -> None:
    first = storage.ensure(tmp_path, KEY)
    (first / "cookies.sqlite").write_text("keep me")
    second = storage.ensure(tmp_path, KEY)

    assert first == second and first.is_dir()
    assert (second / "cookies.sqlite").read_text() == "keep me"


def test_remove_deletes_the_folder_with_what_is_inside(tmp_path: Path) -> None:
    folder = storage.ensure(tmp_path, KEY)
    (folder / "sub").mkdir()
    (folder / "sub" / "file.bin").write_bytes(b"x")
    neighbour = storage.ensure(tmp_path, "f" * 32)

    assert storage.remove(tmp_path, KEY) is True

    assert not folder.exists() and neighbour.exists()
    assert (tmp_path / "profiles").exists()


def test_removing_a_folder_that_is_not_there_is_not_an_error(tmp_path: Path) -> None:
    assert storage.remove(tmp_path, KEY) is False
    assert storage.remove(tmp_path, KEY) is False


def test_remove_refuses_a_bad_key_and_touches_nothing(tmp_path: Path) -> None:
    outside = tmp_path / "keep"
    outside.mkdir()
    (outside / "file").write_text("x")

    with pytest.raises(StorageError):
        storage.remove(tmp_path, "../keep")

    assert (outside / "file").read_text() == "x"


def test_a_link_that_points_outside_is_refused(tmp_path: Path) -> None:
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    (outside / "file").write_text("x")
    (tmp_path / "profiles").mkdir()
    try:
        (tmp_path / "profiles" / KEY).symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("this system does not allow creating links")

    with pytest.raises(StorageError):
        storage.remove(tmp_path, KEY)

    assert (outside / "file").read_text() == "x"


# D40 (N10): in a full test run on Windows, opening two browsers at once once failed with
# "Thư mục dữ liệu nằm ngoài vùng dữ liệu của profile" for a folder inside it. Windows' resolve()
# can give the same folder another spelling (a \\?\ prefix) while another process holds it.
def _other_spelling(path: Path, tmp_path: Path) -> Path:
    if os.name == "nt":
        return Path("\\\\?\\" + str(path))
    alias = tmp_path / "alias"
    if not alias.exists():
        alias.symlink_to(path.parent, target_is_directory=True)
    return alias / path.name


def test_another_spelling_of_the_same_folder_is_inside(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "profiles" / KEY).mkdir(parents=True)
    real_resolve = Path.resolve

    def resolve(self: Path, strict: bool = False) -> Path:
        real = real_resolve(self, strict)
        return _other_spelling(real, tmp_path) if real.name == KEY else real

    monkeypatch.setattr(type(tmp_path), "resolve", resolve)

    path = storage.data_dir(tmp_path, KEY)

    assert path == (tmp_path / "profiles").resolve() / KEY  # the usual spelling comes back
