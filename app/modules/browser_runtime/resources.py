"""Free disk and /dev/shm checks before a browser is opened (D6); RAM is not checked (D19)."""

import logging
import shutil
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

MB = 1024 * 1024
SHM_PATH = "/dev/shm"  # noqa: S108 - shared memory mount, not a temp file

_logged_not_linux = False


def _free_bytes(path: Path | str) -> int:
    return shutil.disk_usage(path).free


@dataclass(frozen=True, slots=True)
class Readers:
    """Where the numbers come from; tests replace them."""

    free_bytes: Callable[[Path | str], int] = _free_bytes
    is_linux: bool = sys.platform.startswith("linux")


def _reset_logged() -> None:
    global _logged_not_linux
    _logged_not_linux = False


def _free_mb(readers: Readers, path: Path | str) -> int | None:
    try:
        return readers.free_bytes(path) // MB
    except OSError:
        return None


def check(settings, data_dir: Path, readers: Readers | None = None) -> str | None:
    """Return a Vietnamese sentence about what is short, or None when all is enough."""
    global _logged_not_linux
    readers = readers or Readers()
    if not readers.is_linux and not _logged_not_linux:
        _logged_not_linux = True
        logger.info("Không phải Linux: bỏ qua kiểm tra /dev/shm")

    disk = _free_mb(readers, data_dir)
    if disk is not None and disk < settings.browser_min_free_disk_mb:
        return (
            f"Ổ đĩa chứa dữ liệu còn {disk} MB trống, cần tối thiểu "
            f"{settings.browser_min_free_disk_mb} MB để mở thêm trình duyệt"
        )

    if readers.is_linux:
        shm = _free_mb(readers, SHM_PATH)
        if shm is not None and shm < settings.browser_min_free_shm_mb:
            return (
                f"{SHM_PATH} còn {shm} MB trống, cần tối thiểu "
                f"{settings.browser_min_free_shm_mb} MB để mở thêm trình duyệt"
            )
    return None
