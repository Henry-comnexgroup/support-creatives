"""Print what pages see of a profile's fingerprint (antidetect-audit F0), for checks on the bench.

    docker compose exec app python -m app.tools.fpcheck --profile 1
    docker compose exec app python -m app.tools.fpcheck --profile 1 --launches 2

Runs in its own process with its own browser runtime, like `app.tools.muse`, so the profile must be
closed on the profile page. It opens the profile with no actor (no automatic Muse login), probes in
an about:blank tab of its own, closes the browser, and prints JSON (`app/modules/browser_runtime/
fpcheck.py`). `--launches 2` opens it twice to compare the canvas across launches. It never prints
a proxy, a password or a cookie.
"""

import argparse
import json
import sys
import threading
import time
from typing import Any

from fastapi import FastAPI

from app.modules.browser_runtime import fpcheck
from app.modules.browser_runtime import service as browser
from app.modules.browser_runtime.launcher import LaunchError
from app.modules.browser_runtime.runtime import BrowserRuntime, ProfileClosed, ProfileNotRunning
from app.modules.profiles import service as profiles

OPEN_TIMEOUT = 90  # seconds for the browser to be running
PROBE_TIMEOUT = 60
CLOSE_TIMEOUT = 30
EXPECTED = (LaunchError, ProfileClosed, ProfileNotRunning, TimeoutError)


def _wait_closed(runtime: BrowserRuntime, profile_id: int) -> None:
    deadline = time.monotonic() + CLOSE_TIMEOUT
    while (state := runtime.status(profile_id)) is not None and state.state == "stopping":
        if time.monotonic() >= deadline:
            return
        threading.Event().wait(0.1)


def _probe_once(app: FastAPI, profile_id: int) -> fpcheck.ProbeResult:
    runtime = browser.runtime_of(app)
    _wait_closed(runtime, profile_id)
    browser.open_profile(app, profile_id, actor=None)  # no actor: no after-open login hook
    try:
        runtime.wait_running(profile_id, timeout=OPEN_TIMEOUT)
        return runtime.submit_on(profile_id, fpcheck.run_probe, timeout=PROBE_TIMEOUT).result()
    finally:
        browser.close_profile(app, profile_id)
        _wait_closed(runtime, profile_id)


def check(app: FastAPI, profile_id: int, launches: int) -> dict[str, Any]:
    """Open the profile `launches` times, probe each time, and report."""
    with app.state.sessionmaker() as db:
        profile = profiles.get_profile(db, profile_id)
        if profile is None:
            raise LaunchError(browser.PROFILE_GONE)
        about = {"id": profile.id, "name": profile.name, "os": profile.os}
    probes: list[dict[str, Any]] = []
    pages: list[str] = []
    with fpcheck.capture_leak_warnings() as warnings:
        for n in range(launches):
            result = _probe_once(app, profile_id)
            probes.append(result.raw)
            if n == 0:
                pages = result.pages
    return {"profile": about, **fpcheck.report(probes, list(warnings), pages)}


def main(argv: list[str] | None = None, *, app: FastAPI | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--profile", type=int, required=True, help="the profile's id")
    parser.add_argument("--launches", type=int, choices=(1, 2), default=1)
    args = parser.parse_args(argv)

    own_app = app is None
    if app is None:
        from app.main import create_app  # here: building the app loads every module

        app = create_app()
    try:
        try:
            report = check(app, args.profile, args.launches)
        except EXPECTED as error:
            print(f"Lỗi: {error}", file=sys.stderr)
            return 1
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    finally:
        if own_app:  # what the app's lifespan does at shutdown: stops the browser runtime
            for hook in list(app.state.shutdown_hooks):
                hook()
            app.state.engine.dispose()


if __name__ == "__main__":
    sys.exit(main())
