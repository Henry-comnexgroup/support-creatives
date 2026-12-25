from pathlib import Path

from app.config import Settings
from app.modules.browser_runtime import permissions, resources
from app.modules.identity.permissions import registry

MB = 1024 * 1024


def make_settings(**values: object) -> Settings:
    return Settings(_env_file=None, env="test", **values)


def readers(
    *,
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

    return resources.Readers(free_bytes=disk, is_linux=linux)


def check(r: resources.Readers, **values: object) -> str | None:
    return resources.check(make_settings(**values), Path("/data"), readers=r)


def test_all_enough_returns_none() -> None:
    assert check(readers()) is None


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
    disk = check(readers(disk_free_mb=1))
    shm = check(readers(shm_free_mb=1))
    assert len({disk, shm}) == 2


def test_missing_shm_is_skipped() -> None:
    assert check(readers(shm_free_mb=None)) is None


def test_not_linux_skips_shm_but_still_checks_disk() -> None:
    r = readers(shm_free_mb=1, linux=False)
    assert check(r) is None
    assert "Ổ đĩa" in (check(readers(linux=False, disk_free_mb=1)) or "")


def test_not_linux_logs_only_once(caplog) -> None:
    resources._reset_logged()
    r = readers(linux=False)
    with caplog.at_level("INFO"):
        check(r)
        check(r)
    assert len([x for x in caplog.records if "Không phải Linux" in x.getMessage()]) == 1


def test_nobody_has_browser_run_by_default() -> None:
    declared = {p.key: p for p in registry}
    assert permissions.BROWSER_RUN == "browser.run"
    assert declared["browser.run"].default_roles == ()  # D27: members had it until then
