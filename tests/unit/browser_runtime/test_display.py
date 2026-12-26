"""D37: the virtual screens of SC_BROWSER_DISPLAY=stream, with stand-in processes."""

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
