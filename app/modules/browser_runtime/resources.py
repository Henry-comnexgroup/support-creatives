"""Free RAM, disk and /dev/shm checks before a browser is opened (D6)."""

import logging
import shutil
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

MB = 1024 * 1024
MEMINFO_PATH = "/proc/meminfo"
CGROUP_MAX_PATH = "/sys/fs/cgroup/memory.max"
CGROUP_CURRENT_PATH = "/sys/fs/cgroup/memory.current"
SHM_PATH = "/dev/shm"  # noqa: S108 - shared memory mount, not a temp file

_logged_not_linux = False


def _read_text(path: str) -> str | None:
    try:
        return Path(path).read_text(encoding="utf-8")
    except OSError:
        return None


def _free_bytes(path: Path | str) -> int:
    return shutil.disk_usage(path).free


@dataclass(frozen=True, slots=True)
class Readers:
    """Where the numbers come from; tests replace them."""

    read_text: Callable[[str], str | None] = _read_text
    free_bytes: Callable[[Path | str], int] = _free_bytes
    is_linux: bool = sys.platform.startswith("linux")


def _reset_logged() -> None:
    global _logged_not_linux
    _logged_not_linux = False


def _mem_available_mb(text: str | None) -> int | None:
    for line in (text or "").splitlines():
        if line.startswith("MemAvailable:"):
            parts = line.split()
            if len(parts) >= 2 and parts[1].isdigit():
                return int(parts[1]) // 1024
    return None


def _cgroup_free_mb(maximum: str | None, current: str | None) -> int | None:
    if maximum is None or current is None:
        return None
    maximum, current = maximum.strip(), current.strip()
    if not (maximum.isdigit() and current.isdigit()):
        return None  # "max" means no limit
    return max(int(maximum) - int(current), 0) // MB


def free_ram_mb(readers: Readers) -> int | None:
    figures = [
        _mem_available_mb(readers.read_text(MEMINFO_PATH)),
        _cgroup_free_mb(readers.read_text(CGROUP_MAX_PATH), readers.read_text(CGROUP_CURRENT_PATH)),
    ]
    known = [figure for figure in figures if figure is not None]
    return min(known) if known else None


def _free_mb(readers: Readers, path: Path | str) -> int | None:
    try:
        return readers.free_bytes(path) // MB
    except OSError:
        return None


def check(settings, data_dir: Path, readers: Readers | None = None) -> str | None:
    """Return a Vietnamese sentence about what is short, or None when all is enough."""
    global _logged_not_linux
    readers = readers or Readers()
    if readers.is_linux:
        ram = free_ram_mb(readers)
        if ram is not None and ram < settings.browser_min_free_mb:
            return (
                f"Máy còn {ram} MB RAM trống, cần tối thiểu {settings.browser_min_free_mb} MB "
                "để mở thêm trình duyệt"
            )
    elif not _logged_not_linux:
        _logged_not_linux = True
        logger.info("Không phải Linux: bỏ qua kiểm tra RAM và /dev/shm")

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
