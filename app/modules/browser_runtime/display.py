"""Virtual screens for SC_BROWSER_DISPLAY=stream (SPEC-amend-d37): one Xvfb and one x11vnc per open
browser, owned by the app.

Camoucat draws on the screen it is handed (`virtual_display=":N"`) and never stops it, so the
runtime stops both processes whenever the browser goes, however it goes. x11vnc listens on
127.0.0.1 only and takes no password: only the app's own WebSocket (`/browser/{id}/stream`), which
checks the login and `browser.run`, can reach it. The screen is a fixed 1920x1080: the app's
fingerprints are at most that big, so the browser never spills over (spike S6, tasks/d37-spike.md).

Blocking calls: the runtime runs them in a worker thread.
"""

import contextlib
import logging
import os
import select
import socket
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

from app.modules.browser_runtime.launcher import LaunchError

logger = logging.getLogger(__name__)

STREAM_SCREEN = (1920, 1080)
XVFB = "Xvfb"
X11VNC = "x11vnc"
START_TIMEOUT = 20.0  # seconds for Xvfb to report its display, or x11vnc to listen
STOP_TIMEOUT = 3.0  # seconds a process gets after SIGTERM before SIGKILL
NO_TCP = ("-nolisten", "tcp")
VNC_FLAGS = ("-shared", "-forever", "-nopw", "-quiet")  # several viewers; no password: see above
NO_XVFB = "Không mở được màn hình ảo (Xvfb) cho chế độ stream"
NO_VNC = "Không mở được x11vnc cho chế độ stream"

Process = subprocess.Popen  # what the starters hand back; tests use stand-ins


FIRST_DISPLAY = 100  # never :0..:99: a host display (WSLg on the bench) may share /tmp/.X11-unix
LAST_DISPLAY = 199
X11_DIR = "/tmp/.X11-unix"  # noqa: S108 - the fixed X11 socket directory, not a temp file


def _taken(number: int) -> bool:
    """A display some X server holds: its lock file in /tmp, or its socket in the X11 directory."""
    lock = f"/tmp/.X{number}-lock"  # noqa: S108 - X's fixed lock path
    return os.path.exists(lock) or os.path.exists(f"{X11_DIR}/X{number}")


def start_xvfb(width: int, height: int) -> tuple[Process, str]:
    """Xvfb on the first free display from :100 → (process, ":N"); `-displayfd` says it is ready.

    Bench, 2026-12-26: with `-displayfd` alone Xvfb took :0, whose socket lives in the directory the
    bench shares with WSLg, replaced WSLg's X0 and removed it on exit. Numbers from 100 keep every
    host display (WSLg, a desktop) out of reach.
    """
    for number in range(FIRST_DISPLAY, LAST_DISPLAY + 1):
        if _taken(number):
            continue
        started = _start_xvfb_on(number, width, height)
        if started is not None:
            return started, f":{number}"
    raise LaunchError(
        f"{NO_XVFB}: không còn số màn hình trống từ :{FIRST_DISPLAY} tới :{LAST_DISPLAY}"
    )


def _start_xvfb_on(number: int, width: int, height: int) -> Process | None:
    """Xvfb on :number, once it reports ready; None when that number turned out to be taken."""
    read_fd, write_fd = os.pipe()
    try:
        try:
            process = subprocess.Popen(  # noqa: S603 - fixed argv, no shell
                [
                    XVFB,
                    f":{number}",
                    "-displayfd",
                    str(write_fd),
                    "-screen",
                    "0",
                    f"{width}x{height}x24",
                    *NO_TCP,
                ],
                pass_fds=(write_fd,),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError as error:
            raise LaunchError(f"{NO_XVFB}: {error}") from None
        finally:
            os.close(write_fd)
        ready, _, _ = select.select([read_fd], [], [], START_TIMEOUT)
        reported = os.read(read_fd, 32).decode(errors="replace").strip() if ready else ""
    finally:
        os.close(read_fd)
    code = process.poll()
    if reported == str(number):
        return process
    if code is not None and not reported:  # it ended by itself at once: another server has it
        return None
    stop_process(process)
    raise LaunchError(f"{NO_XVFB}: Xvfb không báo số màn hình")


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def start_vnc(display: str) -> tuple[Process, int]:
    """x11vnc on `display`, on 127.0.0.1 only → (process, port) once it listens."""
    port = free_port()
    try:
        process = subprocess.Popen(  # noqa: S603 - fixed argv, no shell
            [X11VNC, "-display", display, "-localhost", "-rfbport", str(port), *VNC_FLAGS],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError as error:
        raise LaunchError(f"{NO_VNC}: {error}") from None
    deadline = time.monotonic() + START_TIMEOUT
    while time.monotonic() < deadline:
        if process.poll() is not None:
            break
        with contextlib.suppress(OSError):
            socket.create_connection(("127.0.0.1", port), 0.2).close()
            return process, port
        time.sleep(0.1)
    stop_process(process)
    raise LaunchError(f"{NO_VNC}: x11vnc không mở cổng")


def stop_process(process: Process) -> None:
    """SIGTERM, then SIGKILL if it is still there after STOP_TIMEOUT. Never raises."""
    if process.poll() is not None:
        return
    with contextlib.suppress(Exception):
        process.terminate()
        try:
            process.wait(STOP_TIMEOUT)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(STOP_TIMEOUT)


@dataclass
class Screen:
    display: str
    port: int
    xvfb: Process
    vnc: Process


class StreamDisplays:
    """The screens of the open stream browsers, by profile. Thread-safe."""

    def __init__(
        self,
        xvfb: Callable[[int, int], tuple[Process, str]] = start_xvfb,
        vnc: Callable[[str], tuple[Process, int]] = start_vnc,
        stop: Callable[[Process], None] = stop_process,
    ) -> None:
        self._start_xvfb, self._start_vnc, self._stop = xvfb, vnc, stop
        self._screens: dict[int, Screen] = {}
        self._lock = threading.Lock()

    def start(self, profile_id: int) -> str:
        """A fresh screen for this profile (an old one left behind is stopped first) → ":N"."""
        self.stop(profile_id)
        xvfb, display = self._start_xvfb(*STREAM_SCREEN)
        try:
            vnc, port = self._start_vnc(display)
        except BaseException:
            self._stop(xvfb)
            raise
        with self._lock:
            self._screens[profile_id] = Screen(display, port, xvfb, vnc)
        logger.info("Stream screen %s for profile %s", display, profile_id)
        return display

    def port(self, profile_id: int) -> int | None:
        """x11vnc's port for this profile, while both processes still run."""
        with self._lock:
            screen = self._screens.get(profile_id)
        if screen is None or screen.vnc.poll() is not None or screen.xvfb.poll() is not None:
            return None
        return screen.port

    def stop(self, profile_id: int) -> None:
        """Stop x11vnc, then Xvfb. Calling it again, or for a profile with no screen, is fine."""
        with self._lock:
            screen = self._screens.pop(profile_id, None)
        if screen is None:
            return
        self._stop(screen.vnc)
        self._stop(screen.xvfb)
        logger.info("Stream screen %s of profile %s stopped", screen.display, profile_id)

    def stop_all(self) -> None:
        with self._lock:
            ids = list(self._screens)
        for profile_id in ids:
            self.stop(profile_id)
