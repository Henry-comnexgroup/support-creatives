from pathlib import Path

from app.config import Settings
from app.modules.browser_runtime import permissions, resources
from app.modules.identity.permissions import registry

MB = 1024 * 1024
MEMINFO = "MemTotal:  8000000 kB\nMemFree:  100000 kB\nMemAvailable:  2097152 kB\nBuffers: 1 kB\n"


def make_settings(**values: object) -> Settings:
    return Settings(_env_file=None, env="test", **values)


def readers(
    *,
    meminfo: str | None = MEMINFO,
    cgroup_max: str | None = "max\n",
    cgroup_current: str | None = "0\n",
    disk_free_mb: int = 5000,
    shm_free_mb: int | None = 5000,
    linux: bool = True,
) -> resources.Readers:
    def disk(path: Path | str) -> int:
        if str(path) == resources.SHM_PATH:
            if shm_free_mb is None:
                raise FileNotFoundError(path)
            return shm_free_mb * MB
        return disk_free_mb * MB

    files = {
        resources.MEMINFO_PATH: meminfo,
        resources.CGROUP_MAX_PATH: cgroup_max,
        resources.CGROUP_CURRENT_PATH: cgroup_current,
    }
    return resources.Readers(read_text=files.get, free_bytes=disk, is_linux=linux)


def check(r: resources.Readers, **values: object) -> str | None:
    return resources.check(make_settings(**values), Path("/data"), readers=r)


def test_memavailable_is_read_from_the_sample_file() -> None:
    assert resources.free_ram_mb(readers()) == 2048


def test_cgroup_max_is_ignored() -> None:
    assert resources.free_ram_mb(readers(cgroup_max="max\n", cgroup_current="123\n")) == 2048


def test_cgroup_number_smaller_than_memavailable_wins() -> None:
    r = readers(cgroup_max=f"{1000 * MB}\n", cgroup_current=f"{400 * MB}\n")
    assert resources.free_ram_mb(r) == 600


def test_memavailable_wins_when_smaller_than_cgroup() -> None:
    r = readers(cgroup_max=f"{8000 * MB}\n", cgroup_current=f"{100 * MB}\n")
    assert resources.free_ram_mb(r) == 2048


def test_missing_files_give_no_ram_figure() -> None:
    r = readers(meminfo=None, cgroup_max=None, cgroup_current=None)
    assert resources.free_ram_mb(r) is None


def test_all_enough_returns_none() -> None:
    assert check(readers()) is None


def test_ram_shortage_names_free_and_needed() -> None:
    message = check(readers(meminfo="MemAvailable: 655360 kB\n"))
    assert message == "Máy còn 640 MB RAM trống, cần tối thiểu 1024 MB để mở thêm trình duyệt"


def test_disk_shortage_names_free_and_needed() -> None:
    message = check(readers(disk_free_mb=300), browser_min_free_disk_mb=1024)
    assert message is not None
    assert "300 MB" in message
    assert "1024 MB" in message
    assert "Ổ đĩa" in message


def test_shm_shortage_names_free_and_needed() -> None:
    message = check(readers(shm_free_mb=64))
    assert message is not None
    assert "64 MB" in message
    assert "256 MB" in message
    assert resources.SHM_PATH in message


def test_each_shortage_has_its_own_message() -> None:
    ram = check(readers(meminfo="MemAvailable: 1 kB\n"))
    disk = check(readers(disk_free_mb=1))
    shm = check(readers(shm_free_mb=1))
    assert len({ram, disk, shm}) == 3


def test_missing_shm_is_skipped() -> None:
    assert check(readers(shm_free_mb=None)) is None


def test_not_linux_skips_ram_and_shm_but_still_checks_disk() -> None:
    r = readers(meminfo="MemAvailable: 1 kB\n", shm_free_mb=1, linux=False)
    assert check(r) is None
    assert "Ổ đĩa" in (check(readers(linux=False, disk_free_mb=1)) or "")


def test_not_linux_logs_only_once(caplog) -> None:
    resources._reset_logged()
    r = readers(linux=False)
    with caplog.at_level("INFO"):
        check(r)
        check(r)
    assert len([x for x in caplog.records if "RAM" in x.getMessage()]) == 1


def test_member_has_browser_run_by_default() -> None:
    declared = {p.key: p for p in registry}
    assert permissions.BROWSER_RUN == "browser.run"
    assert "member" in declared["browser.run"].default_roles
