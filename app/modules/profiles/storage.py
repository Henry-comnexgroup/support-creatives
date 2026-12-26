"""The data folders of profiles: the one place that touches them.

Every folder is `<data dir>/profiles/<data_key>`. The key is checked and the final path is
resolved, so a bad key or a link cannot lead outside `<data dir>/profiles`.
"""

import re
import secrets
import shutil
from pathlib import Path

KEY_PATTERN = re.compile(r"[0-9a-f]{32}")


class StorageError(ValueError):
    """A key or path that is not a profile folder."""


def new_key() -> str:
    return secrets.token_hex(16)


def data_dir(root: Path, key: str) -> Path:
    """The folder of this key; refuses anything that does not stay inside `<root>/profiles`."""
    if not KEY_PATTERN.fullmatch(key):
        raise StorageError("Khóa thư mục dữ liệu phải gồm 32 ký tự thập lục phân viết thường.")
    base = (root / "profiles").resolve()
    path = (base / key).resolve()
    if path.parent == base:
        return path
    if _same_folder(path.parent, base):  # D40 (N10): another spelling of the same folder
        return base / key
    raise StorageError("Thư mục dữ liệu nằm ngoài vùng dữ liệu của profile.")


def _same_folder(one: Path, other: Path) -> bool:
    """Whether two paths are one existing folder. On Windows resolve() can spell a folder another
    way (a \\\\?\\ prefix) while another process holds it for a moment (D40, N10); a link that
    leads elsewhere is still another folder."""
    try:
        return one.samefile(other)
    except OSError:
        return False


def ensure(root: Path, key: str) -> Path:
    path = data_dir(root, key)
    path.mkdir(parents=True, exist_ok=True)
    return path


def remove(root: Path, key: str) -> bool:
    """Delete the folder with everything in it. False when there was none."""
    path = data_dir(root, key)
    if not path.exists():
        return False
    shutil.rmtree(path)
    return True
