"""muse-login actions against real Camoucat inside the test image (no network: only 127.0.0.1).

A local page stands in for muse.ai with the bench's XPath values (SPEC-muse-login, assumption 10),
so Playwright's real behaviour is what gets checked: waiting for elements, the last of several
matches, a button that turns enabled, reading text, and the session fetch from inside the tab.
"""

import asyncio
import contextlib
import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from app.config import Settings
from app.modules.browser_runtime.launcher import CamoucatLauncher
from app.modules.browser_runtime.options import camoucat_options
from app.modules.muse_login import actions
from app.modules.muse_login import cookies as cookie_rules
from app.modules.muse_login.errors import LoginFailed, NotLoggedIn
from app.modules.profiles import fingerprint
from tests.support import proxies
from tests.support.browser import FakeLaunchSpec

pytestmark = pytest.mark.linux

PAGE = (Path(__file__).parent / "muse_site" / "index.html").read_bytes()
PASSWORD = "mat-khau-dung"
BENCH_XPATHS = {
    "input.input": "//input",
    "login.button_continue": '//button[@data-pel-click="login_contact_continue_click"]',
    "login.use_password": '//button[@data-pel-click="login_use_password_click"]',
    "input.password": '//input[@type="password"]',
    "login.password_confirm": '//button[@data-pel-click="login_password_confirm_click"]',
    "login.error_login": '//form//*[@role="alert"]',
    "settings.settings": '//button[@aria-label="Settings"]',
    "settings.menu_settings": '//*[@role="menuitem"][@data-pel-click="settings_nav_click"]',
    "logout.logout": '//button//*[text() = "Log out"]',
    "settings.data_controls": '//button//*[text() = "Data controls"]',
    "settings.reset_muse": '//*[starts-with(text(), "Reset")]',
    "settings.input_agent_name": '//input[@placeholder="Agent name"]',
    "settings.button_reset": '//button[.//*[starts-with(normalize-space(text()), "Reset")]]',
}
TIMING = actions.Timing(step=5, check=5, login=10, poll=0.2)
TARGET = actions.Target(email="a@gmail.com", profile_name="linux")


class _Handler(BaseHTTPRequestHandler):
    events: list[tuple[str, str]]

    def _send(self, code: int, body: bytes = b"", headers: tuple = ()) -> None:
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        for key, value in headers:
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if self.path.startswith("/api/session"):
            logged_in = "hatch_sess=ok" in (self.headers.get("Cookie") or "")
            self._send(200 if logged_in else 401)
        else:
            self._send(200, PAGE)

    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers.get("Content-Length", 0))).decode()
        if self.path == "/login":
            data = json.loads(body)
            self.events.append(("login", data["email"]))
            if data["password"] != PASSWORD:
                self._send(401)
                return
            cookies = (("Set-Cookie", "hatch_sess=ok; Path=/"), ("Set-Cookie", "c_user=1; Path=/"))
            self._send(200, headers=cookies)
        elif self.path == "/logout":
            self.events.append(("logout", ""))
            self._send(200, headers=(("Set-Cookie", "hatch_sess=; Max-Age=0; Path=/"),))
        else:
            self.events.append((self.path.strip("/"), body))
            self._send(200)

    def log_message(self, *args: object) -> None:
        pass


@contextlib.contextmanager
def muse_site() -> Iterator[tuple[str, list[tuple[str, str]]]]:
    events: list[tuple[str, str]] = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), type("H", (_Handler,), {"events": events}))
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}", events
    finally:
        server.shutdown()
        server.server_close()


def test_login_reset_and_logout_on_a_real_browser(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # the local page's cookies belong to 127.0.0.1, not to muse.ai
    monkeypatch.setattr(cookie_rules, "KEEP_DOMAINS", ("127.0.0.1",))
    spec = FakeLaunchSpec(
        fingerprint=fingerprint.unpack(fingerprint.pack(fingerprint.generate("windows"))),
        data_dir=tmp_path / "profile",
    )
    options = camoucat_options(
        spec, proxies.GEOIP_KNOWN_IP, Settings(_env_file=None, env="test", browser_headed=False)
    )
    outcome: dict[str, object] = {}

    with muse_site() as (base, events):

        def login_plan(password: str) -> actions.LoginPlan:
            return actions.LoginPlan(TARGET, password, BENCH_XPATHS, base, TIMING)

        plan = actions.ActionPlan(TARGET, BENCH_XPATHS, base, TIMING)

        async def scenario() -> None:
            launcher = CamoucatLauncher()
            await launcher.start()
            try:
                handle = await launcher.launch(options)
                context = handle.context
                try:
                    with pytest.raises(LoginFailed, match=r"^Sai mật khẩu$"):
                        await actions.login(login_plan("sai"), context)
                    outcome["email_keys"] = await context.pages[-1].evaluate(
                        "() => Number(document.getElementById('email').dataset.keys)"
                    )
                    cookies = await actions.login(login_plan(PASSWORD), context)
                    outcome["cookies"] = sorted(c["name"] for c in cookies)
                    again = await actions.login(login_plan("sai"), context)  # already in
                    outcome["again"] = len(again)
                    outcome["agent"] = await actions.reset(plan, context)
                    outcome["tabs_after_reset"] = len(context.pages)
                    await actions.logout(plan, context)
                    with pytest.raises(NotLoggedIn):
                        await actions.reset(plan, context)
                    outcome["tabs_at_end"] = len(context.pages)
                finally:
                    await handle.close()
            finally:
                await launcher.stop()

        asyncio.run(scenario())

    # typed key by key (antidetect T16): a key per character, plus Shift for "@"; fill() sends none
    assert outcome["email_keys"] >= len(TARGET.email)
    assert outcome["cookies"] == ["c_user", "hatch_sess"]
    assert outcome["again"] == 2
    assert outcome["agent"] == "Muse"
    assert outcome["tabs_after_reset"] == outcome["tabs_at_end"] == 1
    assert events == [
        ("login", "a@gmail.com"),
        ("login", "a@gmail.com"),
        ("reset", "Muse"),  # typed into the dialog, the Reset button enabled, then clicked
        ("logout", ""),
    ]


def test_pasted_cookies_are_tried_once_and_taken_out_exactly_on_a_real_browser(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """D38: add_cookies and clear_cookies(name=, domain=, path=) with Camoucat's real semantics."""
    monkeypatch.setattr(cookie_rules, "KEEP_DOMAINS", ("127.0.0.1", "facebook.com", "muse.ai"))
    spec = FakeLaunchSpec(
        fingerprint=fingerprint.unpack(fingerprint.pack(fingerprint.generate("windows"))),
        data_dir=tmp_path / "profile",
    )
    options = camoucat_options(
        spec, proxies.GEOIP_KNOWN_IP, Settings(_env_file=None, env="test", browser_headed=False)
    )
    outcome: dict[str, object] = {}

    def local(name: str, value: str) -> dict[str, object]:
        return {"name": name, "value": value, "domain": "127.0.0.1", "path": "/"}

    meta = [
        {"name": "c_user", "value": "1", "domain": ".facebook.com", "path": "/", "secure": True},
        {"name": "__Host-hatch_x", "value": "h", "url": "https://muse.ai/", "secure": True},
    ]

    with muse_site() as (base, events):

        def plan(seed: list[dict[str, object]]) -> actions.LoginPlan:
            return actions.LoginPlan(TARGET, PASSWORD, BENCH_XPATHS, base, TIMING, seed=tuple(seed))

        async def scenario() -> None:
            launcher = CamoucatLauncher()
            await launcher.start()
            try:
                handle = await launcher.launch(options)
                context = handle.context
                try:
                    # the same name on another domain must survive the take-out
                    await context.add_cookies(
                        [{"name": "c_user", "value": "keep", "domain": ".muse.ai", "path": "/"}]
                    )
                    await context.add_cookies(meta)
                    await actions._take_out(context, meta)
                    outcome["left"] = sorted(
                        (c["name"], c["domain"]) for c in await context.cookies()
                    )
                    dead = plan([local("hatch_sess", "het-han")])
                    await actions.login(dead, context)  # falls back to the password
                    outcome["dead"] = dead.seed_report.outcome
                    await context.clear_cookies()
                    used = plan([local("hatch_sess", "ok")])
                    await actions.login(used, context)
                    outcome["used"] = used.seed_report.outcome
                finally:
                    await handle.close()
            finally:
                await launcher.stop()

        asyncio.run(scenario())

    assert outcome["left"] == [("c_user", ".muse.ai")]
    assert outcome["dead"] == "dead" and outcome["used"] == "used"
    assert events == [("login", "a@gmail.com")]  # only the dead cookie needed the password
