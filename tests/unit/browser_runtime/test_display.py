"""D37: the virtual screens of SC_BROWSER_DISPLAY=stream, with stand-in processes."""

import io
import os
import subprocess

import pytest

from app.modules.browser_runtime import display
from app.modules.browser_runtime.display import STREAM_SCREEN, StreamDisplays
from app.modules.browser_runtime.launcher import LaunchError


class Proc:
    def __init__(self, name: str, *, hangs: bool = False) -> None:
        self.name, self.hangs = name, hangs
        self.code: int | None = None
        self.calls: list[str] = []

    def poll(self) -> int | None:
        return self.code

    def terminate(self) -> None:
        self.calls.append("terminate")
        if not self.hangs:
            self.code = 0

    def kill(self) -> None:
        self.calls.append("kill")
        self.code = -9

    def wait(self, timeout: float | None = None) -> int:
        if self.code is None:
            raise subprocess.TimeoutExpired(self.name, timeout or 0)
        return self.code


class Starters:
    def __init__(self) -> None:
        self.sizes: list[tuple[int, int]] = []
        self.made: list[Proc] = []
        self.stopped: list[str] = []
        self.vnc_fails = False
        self.number = 0

    def xvfb(self, width: int, height: int) -> tuple[Proc, str]:
        self.sizes.append((width, height))
        self.number += 1
        proc = Proc(f"xvfb{self.number}")
        self.made.append(proc)
        return proc, f":{self.number}"

    def vnc(self, screen: str) -> tuple[Proc, int]:
        if self.vnc_fails:
            raise LaunchError("x11vnc không mở cổng")
        proc = Proc(f"vnc{screen}")
        self.made.append(proc)
        return proc, 5900 + int(screen[1:])

    def stop(self, proc: Proc) -> None:
        self.stopped.append(proc.name)
        proc.code = 0

    def displays(self) -> StreamDisplays:
        return StreamDisplays(self.xvfb, self.vnc, self.stop)


def test_start_gives_a_fixed_full_hd_screen_and_its_vnc_port() -> None:
    starters = Starters()
    displays = starters.displays()

    assert displays.start(7) == ":1"
    assert starters.sizes == [STREAM_SCREEN] == [(1920, 1080)]
    assert displays.port(7) == 5901
    assert displays.port(8) is None


def test_stop_ends_vnc_then_xvfb_and_can_be_called_again() -> None:
    starters = Starters()
    displays = starters.displays()
    displays.start(7)

    displays.stop(7)
    displays.stop(7)

    assert starters.stopped == ["vnc:1", "xvfb1"]
    assert displays.port(7) is None


def test_a_new_start_for_the_same_profile_stops_the_old_screen_first() -> None:
    starters = Starters()
    displays = starters.displays()
    displays.start(7)

    assert displays.start(7) == ":2"
    assert starters.stopped == ["vnc:1", "xvfb1"]


def test_vnc_failing_stops_the_xvfb_it_was_for() -> None:
    starters = Starters()
    starters.vnc_fails = True
    displays = starters.displays()

    with pytest.raises(LaunchError, match="x11vnc"):
        displays.start(7)

    assert starters.stopped == ["xvfb1"]
    assert displays.port(7) is None


def test_a_dead_process_has_no_port() -> None:
    starters = Starters()
    displays = starters.displays()
    displays.start(7)

    starters.made[0].code = 1  # Xvfb died

    assert displays.port(7) is None


def test_stop_all_ends_every_screen() -> None:
    starters = Starters()
    displays = starters.displays()
    displays.start(1)
    displays.start(2)

    displays.stop_all()

    assert sorted(starters.stopped) == ["vnc:1", "vnc:2", "xvfb1", "xvfb2"]


def test_stop_process_terminates_then_kills_one_that_hangs() -> None:
    quiet, stuck, gone = Proc("a"), Proc("b", hangs=True), Proc("c")
    gone.code = 0

    for proc in (quiet, stuck, gone):
        display.stop_process(proc)  # type: ignore[arg-type]

    assert quiet.calls == ["terminate"]
    assert stuck.calls == ["terminate", "kill"]
    assert gone.calls == []


def test_free_port_is_a_local_port_number() -> None:
    assert 0 < display.free_port() < 65536


# ----- the real starters, subprocess, select and socket stood in for (Linux runs them) -----


class StartedProc(Proc):
    """What subprocess.Popen gives back; for Xvfb it also writes the display to -displayfd."""

    def __init__(self, argv: list[str], **kwargs: object) -> None:
        super().__init__(argv[0])
        self.argv, self.kwargs = argv, kwargs
        fd = int(argv[argv.index("-displayfd") + 1]) if "-displayfd" in argv else None
        if Popen.dies or argv[1:2] in ([f":{n}"] for n in Popen.taken):
            self.code = 1  # ends at once, saying nothing
        elif fd is not None and Popen.number is not None:
            os.write(fd, f"{argv[1].lstrip(':')}\n".encode())


class Popen:
    number: int | None = 42  # None: Xvfb runs but never reports
    dies = False
    taken: tuple[int, ...] = ()  # displays whose Xvfb ends at once (another server has them)
    made: list[StartedProc] = []  # noqa: RUF012 - reset by the fixture

    def __new__(cls, argv: list[str], **kwargs: object) -> StartedProc:  # type: ignore[misc]
        proc = StartedProc(argv, **kwargs)
        cls.made.append(proc)
        return proc


@pytest.fixture
def popen(monkeypatch: pytest.MonkeyPatch) -> type[Popen]:
    Popen.number, Popen.dies, Popen.made, Popen.taken = 42, False, [], ()
    monkeypatch.setattr(display.subprocess, "Popen", Popen)
    monkeypatch.setattr(display, "_taken", lambda number: False)
    monkeypatch.setattr(display.select, "select", lambda r, w, x, timeout: (r, w, x))
    monkeypatch.setattr(display, "START_TIMEOUT", 0.3)
    return Popen


def test_start_xvfb_starts_at_display_100_never_a_host_display(popen: type[Popen]) -> None:
    proc, screen = display.start_xvfb(1920, 1080)

    assert screen == ":100"
    argv = proc.argv  # type: ignore[attr-defined]
    assert argv[:3] == ["Xvfb", ":100", "-displayfd"]
    assert argv[4:] == ["-screen", "0", "1920x1080x24", "-nolisten", "tcp"]


def test_start_xvfb_skips_a_display_whose_lock_or_socket_is_there(popen, monkeypatch) -> None:
    monkeypatch.setattr(display, "_taken", lambda number: number in (100, 101))

    assert display.start_xvfb(1920, 1080)[1] == ":102"


def test_start_xvfb_moves_on_when_xvfb_says_the_display_is_taken(popen: type[Popen]) -> None:
    popen.taken = (100,)

    assert display.start_xvfb(1920, 1080)[1] == ":101"
    assert [p.argv[1] for p in popen.made] == [":100", ":101"]  # type: ignore[attr-defined]


def test_taken_looks_at_the_lock_file_and_the_socket(monkeypatch) -> None:
    seen: list[str] = []
    monkeypatch.setattr(display.os.path, "exists", lambda path: seen.append(path) or False)

    assert display._taken(100) is False
    assert seen == ["/tmp/.X100-lock", "/tmp/.X11-unix/X100"]  # noqa: S108 - X's fixed paths


def test_start_xvfb_that_names_no_display_is_stopped_and_fails(popen: type[Popen]) -> None:
    popen.number = None

    with pytest.raises(LaunchError, match="Xvfb không báo số màn hình"):
        display.start_xvfb(1920, 1080)

    assert popen.made[0].calls == ["terminate"]


def test_start_vnc_listens_on_localhost_only(popen: type[Popen], monkeypatch) -> None:
    monkeypatch.setattr(display.socket, "create_connection", lambda *_a, **_k: io.BytesIO())

    proc, port = display.start_vnc(":42")

    argv = proc.argv  # type: ignore[attr-defined]
    assert argv[:3] == ["x11vnc", "-display", ":42"]
    assert "-localhost" in argv and argv[argv.index("-rfbport") + 1] == str(port)
    assert "-nopw" in argv and "-shared" in argv


def test_start_vnc_that_dies_fails(popen: type[Popen]) -> None:
    popen.dies = True

    with pytest.raises(LaunchError, match="x11vnc không mở cổng"):
        display.start_vnc(":42")


@pytest.mark.parametrize("starter", ["xvfb", "vnc"])
def test_a_missing_program_fails_with_its_name(monkeypatch, starter: str) -> None:
    def missing(*_a: object, **_k: object) -> None:
        raise FileNotFoundError("No such file or directory")

    monkeypatch.setattr(display.subprocess, "Popen", missing)

    with pytest.raises(LaunchError, match="Xvfb" if starter == "xvfb" else "x11vnc"):
        display.start_xvfb(1920, 1080) if starter == "xvfb" else display.start_vnc(":1")
