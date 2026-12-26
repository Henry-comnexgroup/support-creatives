import asyncio
import time
import zlib
from pathlib import Path

import pytest

from app.config import Settings
from app.modules.browser_runtime import options as options_module
from app.modules.browser_runtime.launcher import Handle, Launcher, LaunchError
from app.modules.browser_runtime.options import NO_DISPLAY, camoucat_options, display_problem
from tests.support.browser import FakeHandle, FakeLauncher, FakeLaunchSpec

PASSWORD = "s3cret-pw"
PROXY = {"server": "http://10.0.0.1:8080", "username": "user", "password": PASSWORD}


def make_settings(**values: object) -> Settings:
    return Settings(_env_file=None, env="test", **{"browser_headed": False, **values})


def make_spec(proxy: dict | None = None) -> FakeLaunchSpec:
    return FakeLaunchSpec(
        fingerprint={"navigator.userAgent": "UA"}, data_dir=Path("/data/p1"), proxy=proxy
    )


def test_with_proxy_uses_playwright_proxy_and_exit_ip() -> None:
    options = camoucat_options(make_spec(PROXY), "203.0.113.7", make_settings())
    assert options["proxy"] == PROXY
    assert options["geoip"] == "203.0.113.7"
    assert options["telemetry"] is False
    assert options["persistent_context"] is True
    assert options["user_data_dir"] == str(Path("/data/p1"))
    assert "i_know_what_im_doing" not in options


def test_without_proxy_has_no_proxy_key_and_machine_ip() -> None:
    options = camoucat_options(make_spec(None), "198.51.100.9", make_settings())
    assert "proxy" not in options
    assert options["geoip"] == "198.51.100.9"
    assert options["telemetry"] is False


def test_fingerprint_is_the_same_object() -> None:
    spec = make_spec()
    assert camoucat_options(spec, "1.1.1.1", make_settings())["fingerprint"] is spec.fingerprint


def test_headless_when_turned_off_and_no_display_check(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DISPLAY", raising=False)
    assert camoucat_options(make_spec(), "1.1.1.1", make_settings())["headless"] is True


@pytest.fixture
def x11(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An X socket directory holding the socket of display :99."""
    (tmp_path / "X99").touch()
    monkeypatch.setattr(options_module, "X11_SOCKET_DIR", tmp_path)
    return tmp_path


def test_headed_with_display_and_socket(monkeypatch: pytest.MonkeyPatch, x11: Path) -> None:
    monkeypatch.setenv("DISPLAY", ":99")
    options = camoucat_options(make_spec(), "1.1.1.1", make_settings(browser_headed=True))
    assert options["headless"] is False


def test_headed_without_display_fails(monkeypatch: pytest.MonkeyPatch, x11: Path) -> None:
    monkeypatch.delenv("DISPLAY", raising=False)
    with pytest.raises(LaunchError) as error:
        camoucat_options(make_spec(), "1.1.1.1", make_settings(browser_headed=True))
    assert error.value.message == NO_DISPLAY


def test_headed_with_display_but_no_socket_fails(
    monkeypatch: pytest.MonkeyPatch, x11: Path
) -> None:
    monkeypatch.setenv("DISPLAY", ":0")  # x11 only has X99
    with pytest.raises(LaunchError) as error:
        camoucat_options(make_spec(), "1.1.1.1", make_settings(browser_headed=True))
    assert error.value.message == NO_DISPLAY


def test_no_display_sentence_says_how_to_fix() -> None:
    assert NO_DISPLAY == (
        "Chưa có màn hình cho chế độ có cửa sổ. Cấu hình WSLg theo README, "
        "hoặc đặt SC_BROWSER_HEADED=0 để chạy ngầm."
    )


@pytest.mark.parametrize("display", ["", "  "])
def test_display_problem_without_display(tmp_path: Path, display: str) -> None:
    assert display_problem({"DISPLAY": display}, tmp_path) == NO_DISPLAY
    assert display_problem({}, tmp_path) == NO_DISPLAY


@pytest.mark.parametrize("display", [":0", ":0.0", "unix:0", "unix:0.1"])
def test_display_problem_local_display_needs_its_socket(tmp_path: Path, display: str) -> None:
    assert display_problem({"DISPLAY": display}, tmp_path) == NO_DISPLAY
    (tmp_path / "X0").touch()
    assert display_problem({"DISPLAY": display}, tmp_path) is None


@pytest.mark.parametrize("display", ["host.docker.internal:0", "10.0.0.5:1.0"])
def test_display_problem_network_display_needs_no_socket(tmp_path: Path, display: str) -> None:
    assert display_problem({"DISPLAY": display}, tmp_path) is None


def test_launch_error_never_shows_proxy_password() -> None:
    error = LaunchError("Không mở được", secrets=[PASSWORD])
    assert str(error) == "Không mở được"
    assert PASSWORD not in repr(error)
    leaky = LaunchError(f"Proxy http://user:{PASSWORD}@10.0.0.1 lỗi", secrets=[PASSWORD])
    assert PASSWORD not in str(leaky)
    assert PASSWORD not in repr(leaky)


def test_options_does_not_log_password(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level("DEBUG")
    camoucat_options(make_spec(PROXY), "1.1.1.1", make_settings())
    assert PASSWORD not in caplog.text


def test_fakes_satisfy_protocols() -> None:
    launcher: Launcher = FakeLauncher()
    handle: Handle = FakeHandle()
    assert launcher is not None and handle is not None


def test_fake_launcher_returns_handle_and_records_options() -> None:
    asyncio.run(_fake_launcher_returns_handle_and_records_options())


async def _fake_launcher_returns_handle_and_records_options() -> None:
    launcher = FakeLauncher()
    handle = await launcher.launch({"a": 1})
    assert isinstance(handle, FakeHandle)
    assert launcher.calls == [{"a": 1}]
    assert launcher.running == 1
    await handle.close()
    assert launcher.running == 0
    assert launcher.closed == 1


def test_fake_launcher_counts_peak_concurrency() -> None:
    asyncio.run(_fake_launcher_counts_peak_concurrency())


async def _fake_launcher_counts_peak_concurrency() -> None:
    launcher = FakeLauncher(delay=0.05)
    handles = await asyncio.gather(*(launcher.launch({}) for _ in range(4)))
    assert launcher.max_concurrent_launches == 4
    assert launcher.concurrent_launches == 0
    assert len(handles) == 4


def test_fake_launcher_scripted_failures_by_call_order() -> None:
    asyncio.run(_fake_launcher_scripted_failures_by_call_order())


async def _fake_launcher_scripted_failures_by_call_order() -> None:
    boom = LaunchError("hỏng")
    launcher = FakeLauncher(failures={1: boom})
    await launcher.launch({})
    with pytest.raises(LaunchError):
        await launcher.launch({})
    await launcher.launch({})
    assert launcher.calls_count == 3


def test_fake_launcher_failure_by_function() -> None:
    asyncio.run(_fake_launcher_failure_by_function())


async def _fake_launcher_failure_by_function() -> None:
    def fail(options: dict) -> Exception | None:
        return LaunchError("x") if options.get("bad") else None

    launcher = FakeLauncher(fail_when=fail)
    await launcher.launch({})
    with pytest.raises(LaunchError):
        await launcher.launch({"bad": True})
    assert launcher.concurrent_launches == 0


def test_fake_handle_screenshot_is_png() -> None:
    asyncio.run(_fake_handle_screenshot_is_png())


async def _fake_handle_screenshot_is_png() -> None:
    data = await FakeHandle().screenshot()
    assert data.startswith(b"\x89PNG\r\n\x1a\n")
    pos = 8
    chunks = []
    while pos < len(data):
        length = int.from_bytes(data[pos : pos + 4], "big")
        kind = data[pos + 4 : pos + 8]
        body = data[pos + 8 : pos + 8 + length]
        crc = int.from_bytes(data[pos + 8 + length : pos + 12 + length], "big")
        assert zlib.crc32(kind + body) == crc
        chunks.append(kind)
        pos += 12 + length
    assert chunks[0] == b"IHDR"
    assert chunks[-1] == b"IEND"


def test_fake_handle_simulate_closed_calls_callbacks() -> None:
    asyncio.run(_fake_handle_simulate_closed_calls_callbacks())


async def _fake_handle_simulate_closed_calls_callbacks() -> None:
    handle = FakeHandle()
    seen: list[int] = []
    handle.on_closed(lambda: seen.append(1))
    handle.on_closed(lambda: seen.append(2))
    handle.simulate_closed()
    assert seen == [1, 2]


def test_fake_handle_page_info() -> None:
    asyncio.run(_fake_handle_page_info())


async def _fake_handle_page_info() -> None:
    assert await _info(FakeHandle(url="https://x", title="T")) == ("https://x", "T")


async def _info(handle: FakeHandle) -> tuple[str, str]:
    return handle.current_page_info()


def test_fake_handle_can_hang_on_close() -> None:
    asyncio.run(_fake_handle_can_hang_on_close())


async def _fake_handle_can_hang_on_close() -> None:
    handle = FakeHandle(hang_on_close=True)
    start = time.monotonic()
    with pytest.raises(TimeoutError):
        await asyncio.wait_for(handle.close(), 0.1)
    assert time.monotonic() - start < 2


def test_fake_launcher_start_stop_are_recorded() -> None:
    asyncio.run(_fake_launcher_start_stop_are_recorded())


async def _fake_launcher_start_stop_are_recorded() -> None:
    launcher = FakeLauncher()
    assert (launcher.started, launcher.stopped) == (0, 0)
    await launcher.start()
    await launcher.stop()
    assert (launcher.started, launcher.stopped) == (1, 1)


# ----- D37: stream -----


def test_stream_opens_with_a_window_and_needs_no_display(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DISPLAY", raising=False)

    options = camoucat_options(make_spec(), "1.1.1.1", make_settings(browser_display="stream"))

    assert options["headless"] is False
    assert "virtual_display" not in options  # the runtime adds its own screen


def test_display_headless_wins_over_headed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DISPLAY", raising=False)
    settings = make_settings(browser_headed=True, browser_display="headless")

    assert camoucat_options(make_spec(), "1.1.1.1", settings)["headless"] is True


# ----- antidetect-audit T6 (choice B): stock canvas for a Linux identity -----


def spec_claiming(platform: str | None) -> FakeLaunchSpec:
    navigator = {} if platform is None else {"platform": platform}
    return FakeLaunchSpec(fingerprint={"navigator": navigator}, data_dir=Path("/data/p1"))


def test_a_linux_identity_keeps_stock_canvas() -> None:
    options = camoucat_options(spec_claiming("Linux x86_64"), "1.1.1.1", make_settings())

    assert options["canvas_noise"] is False


@pytest.mark.parametrize("platform", ["Win32", "MacIntel", None])
def test_another_identity_leaves_canvas_noise_to_camoucat(platform: str | None) -> None:
    options = camoucat_options(spec_claiming(platform), "1.1.1.1", make_settings())

    assert "canvas_noise" not in options
