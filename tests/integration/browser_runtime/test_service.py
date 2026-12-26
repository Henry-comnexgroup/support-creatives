import threading

import pytest
from fastapi import FastAPI
from sqlalchemy import select

from app.modules.browser_runtime import service
from app.modules.identity.models import Role
from app.modules.profiles import service as profiles
from app.modules.profiles.models import Profile
from app.modules.proxies.models import Proxy
from tests.integration.browser_runtime.conftest import wait_until
from tests.integration.profiles.conftest import add_profile
from tests.integration.proxies.conftest import add_proxy
from tests.support import proxies as servers
from tests.support.browser import FakeLauncher

PROXY_FAILED = "Không mở trình duyệt để tránh lộ IP thật."


@pytest.fixture
def ready(runtime_app: FastAPI, ip_url: str) -> FastAPI:
    """Proxy and machine-IP checks go to the local echo server."""
    runtime_app.state.settings = runtime_app.state.settings.model_copy(
        update={"proxy_check_url": f"{ip_url}/ip", "proxy_check_timeout": 3}
    )
    return runtime_app


def make_profile(app: FastAPI, **values: object) -> int:
    with app.state.sessionmaker() as db:
        return add_profile(db, **values).id


def make_proxy(app: FastAPI, host: str, port: int, **login: str) -> int:
    return add_proxy(app, host, port, **login)


def state_of(app: FastAPI, profile_id: int):
    return service.runtime_of(app).status(profile_id)


def settled(app: FastAPI, profile_id: int) -> None:
    wait_until(lambda: state_of(app, profile_id).state != "starting")


# ----- open -----


def test_open_through_a_proxy_that_works(
    ready: FastAPI, launcher: FakeLauncher, http_proxy_port: int
) -> None:
    proxy_id = make_proxy(ready, "127.0.0.1", http_proxy_port)
    profile_id = make_profile(ready, proxy_id=proxy_id)

    assert service.open_profile(ready, profile_id, "an") is True
    settled(ready, profile_id)

    state = state_of(ready, profile_id)
    assert state.state == "running" and state.direct is False and state.actor == "an"
    options = launcher.calls[0]
    assert options["geoip"] == servers.FAKE_EXIT_IP
    assert options["proxy"]["server"] == f"http://127.0.0.1:{http_proxy_port}"
    with ready.state.sessionmaker() as db:
        assert db.get(Profile, profile_id).last_opened_at is not None
        proxy = db.get(Proxy, proxy_id)
        assert proxy.status == "ok" and proxy.exit_ip == servers.FAKE_EXIT_IP


def test_a_failing_proxy_stops_the_open_and_never_falls_back_to_the_machine_ip(
    ready: FastAPI, launcher: FakeLauncher
) -> None:
    proxy_id = make_proxy(
        ready, "127.0.0.1", servers.closed_port(), username="u", password="bi-mat-123"
    )
    profile_id = make_profile(ready, proxy_id=proxy_id)

    service.open_profile(ready, profile_id, "an")
    settled(ready, profile_id)

    state = state_of(ready, profile_id)
    assert state.state == "failed"
    assert state.reason.startswith("Proxy lỗi: ") and state.reason.endswith(PROXY_FAILED)
    assert "bi-mat-123" not in state.reason
    assert launcher.calls_count == 0
    with ready.state.sessionmaker() as db:
        assert db.get(Proxy, proxy_id).status == "error"
        assert db.get(Profile, profile_id).last_opened_at is None


def test_without_a_proxy_the_machine_ip_is_used_and_the_proxy_store_is_untouched(
    ready: FastAPI, launcher: FakeLauncher
) -> None:
    other = make_proxy(ready, "10.9.9.9", 8080)
    profile_id = make_profile(ready)

    service.open_profile(ready, profile_id, "an")
    settled(ready, profile_id)

    state = state_of(ready, profile_id)
    assert state.state == "running" and state.direct is True
    assert launcher.calls[0]["geoip"] == servers.FAKE_EXIT_IP
    assert "proxy" not in launcher.calls[0]
    with ready.state.sessionmaker() as db:
        proxy = db.get(Proxy, other)
        assert proxy.status == "unchecked" and proxy.last_checked_at is None


def test_without_a_proxy_and_no_machine_ip_the_open_fails(
    ready: FastAPI, launcher: FakeLauncher
) -> None:
    ready.state.settings = ready.state.settings.model_copy(
        update={"proxy_check_url": f"http://127.0.0.1:{servers.closed_port()}/ip"}
    )
    profile_id = make_profile(ready)

    service.open_profile(ready, profile_id, "an")
    settled(ready, profile_id)

    state = state_of(ready, profile_id)
    assert state.state == "failed"
    assert state.reason == "Không tra được IP của máy: Không kết nối được dịch vụ kiểm tra IP"
    assert launcher.calls_count == 0


def test_missing_resources_fail_with_the_resources_sentence(
    ready: FastAPI, launcher: FakeLauncher
) -> None:
    ready.state.settings.data_dir.mkdir(parents=True, exist_ok=True)  # the disk check needs it
    ready.state.settings = ready.state.settings.model_copy(
        update={"browser_min_free_disk_mb": 10**9}
    )
    profile_id = make_profile(ready)

    service.open_profile(ready, profile_id, "an")
    settled(ready, profile_id)

    state = state_of(ready, profile_id)
    assert state.state == "failed" and state.reason.startswith("Ổ đĩa chứa dữ liệu còn")
    assert launcher.calls_count == 0


def test_a_profile_deleted_while_waiting_for_its_turn_fails(ready: FastAPI) -> None:
    ready.state.settings = ready.state.settings.model_copy(update={"browser_launch_concurrency": 1})
    ready.state.browser_launcher_factory = lambda: FakeLauncher(delay=0.4)
    first, second = make_profile(ready, name="A"), make_profile(ready, name="B")

    service.open_profile(ready, first, "an")
    service.open_profile(ready, second, "an")
    with ready.state.sessionmaker() as db:
        db.delete(db.get(Profile, second))
        db.commit()
    settled(ready, second)

    state = state_of(ready, second)
    assert state.state == "failed" and state.reason == "Profile không còn"


def test_opening_an_open_profile_is_refused(ready: FastAPI, launcher: FakeLauncher) -> None:
    profile_id = make_profile(ready)
    assert service.open_profile(ready, profile_id, "an") is True
    settled(ready, profile_id)

    assert service.open_profile(ready, profile_id, "bình") is False
    assert launcher.calls_count == 1


# ----- close and the delete guard -----


def test_an_open_profile_cannot_be_deleted_or_regenerated_until_it_is_closed(
    ready: FastAPI,
) -> None:
    profile_id = make_profile(ready)
    service.open_profile(ready, profile_id, "an")
    wait_until(lambda: profiles.blocked_reason(profile_id) is not None)  # starting counts
    settled(ready, profile_id)

    assert profiles.blocked_reason(profile_id) == "Đang mở trình duyệt, tắt trước"
    with ready.state.sessionmaker() as db:
        profile = db.get(Profile, profile_id)
        with pytest.raises(profiles.ProfileActionError, match="Đang mở trình duyệt, tắt trước"):
            profiles.delete_profile(db, ready.state.settings, profile)
        with pytest.raises(profiles.ProfileActionError, match="Đang mở trình duyệt, tắt trước"):
            profiles.regenerate_fingerprint(db, profile, "windows")

    assert service.close_profile(ready, profile_id) is True
    wait_until(lambda: profiles.blocked_reason(profile_id) is None)
    with ready.state.sessionmaker() as db:
        profile = db.get(Profile, profile_id)
        assert profiles.delete_profile(db, ready.state.settings, profile) is None


def test_close_is_false_when_nothing_runs_and_creates_nothing(ready: FastAPI) -> None:
    assert service.close_profile(ready, 1) is False
    assert getattr(ready.state, "browser_runtime", None) is None


# ----- life cycle of the runtime -----


def _runtime_threads() -> int:
    return sum(t.name == "browser-runtime" for t in threading.enumerate())


def test_the_runtime_is_created_on_first_use_and_stopped_by_a_shutdown_hook(
    ready: FastAPI, launcher: FakeLauncher
) -> None:
    before = _runtime_threads()
    assert getattr(ready.state, "browser_runtime", None) is None
    assert profiles.blocked_reason(1) is None  # the guard does not create it either
    assert getattr(ready.state, "browser_runtime", None) is None
    assert _runtime_threads() == before

    runtime = service.runtime_of(ready)

    assert service.runtime_of(ready) is runtime
    assert _runtime_threads() == before + 1
    assert runtime.shutdown in ready.state.shutdown_hooks
    profile_id = make_profile(ready)
    service.open_profile(ready, profile_id, "an")
    settled(ready, profile_id)
    for hook in list(ready.state.shutdown_hooks):
        hook()
    assert launcher.closed == 1 and launcher.stopped == 1
    assert _runtime_threads() == before


def test_shutdown_removes_the_guard_so_apps_do_not_pile_them_up(runtime_app: FastAPI) -> None:
    guards = profiles._delete_guards
    assert len(guards) >= 1
    size = len(guards)

    for hook in list(runtime_app.state.shutdown_hooks):
        hook()

    assert len(guards) == size - 1


# ----- permission -----


def test_the_member_group_no_longer_has_browser_run(app: FastAPI) -> None:
    with app.state.sessionmaker() as db:
        member = db.scalars(select(Role).where(Role.key == "member")).one()
        assert "browser.run" not in {p.key for p in member.permissions}  # D27


# ----- antidetect-audit F4: one language per exit, not a draw at each launch -----


class _GeoUS:
    def country_of(self, ip: str) -> str | None:
        return "US"

    def timezone_of(self, ip: str) -> str | None:
        return "America/New_York"


def test_the_browser_speaks_the_exit_country_s_main_language_every_time(
    ready: FastAPI, launcher: FakeLauncher, http_proxy_port: int
) -> None:
    ready.state.geoip = _GeoUS()
    proxy_id = make_proxy(ready, "127.0.0.1", http_proxy_port)
    profile_id = make_profile(ready, proxy_id=proxy_id)

    for _ in range(2):
        assert service.open_profile(ready, profile_id, None) is True
        settled(ready, profile_id)
        service.close_profile(ready, profile_id)
        wait_until(lambda: state_of(ready, profile_id) is None)

    assert [call.get("locale") for call in launcher.calls] == ["en-US", "en-US"]


def test_an_unknown_country_leaves_the_language_to_camoucat(
    ready: FastAPI, launcher: FakeLauncher, http_proxy_port: int
) -> None:
    ready.state.geoip = None
    proxy_id = make_proxy(ready, "127.0.0.1", http_proxy_port)
    profile_id = make_profile(ready, proxy_id=proxy_id)

    assert service.open_profile(ready, profile_id, None) is True
    settled(ready, profile_id)

    assert "locale" not in launcher.calls[-1]
