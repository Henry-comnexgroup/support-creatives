"""python -m tool_muse selfcheck — mở Chrome như một lô (cửa sổ thật, trên Xvfb trong image), vào about:blank, in phiên bản.

Không vào muse.ai, không cần nick hay token. Dùng để soát image và máy có Chrome chạy được không.
"""

from __future__ import annotations

import os
import sys

USAGE = "Dùng: python -m tool_muse selfcheck"


def selfcheck() -> int:
    from playwright.sync_api import sync_playwright

    from .engine.muse import MuseEngine

    engine = MuseEngine({"browser": os.environ.get("TOOL_MUSE_BROWSER") or "auto"}, None)
    print("trình duyệt:", engine.browser, engine.browser_path or "(Chromium của Playwright)")
    print("DISPLAY:", os.environ.get("DISPLAY") or "(không có)")
    with sync_playwright() as p:
        ctx = engine._launch(p, {"id": "selfcheck", "email": "selfcheck"}, headless=True)
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto("about:blank")
            print("user agent:", page.evaluate("navigator.userAgent"))
            print("navigator.webdriver:", page.evaluate("navigator.webdriver"))
        finally:
            ctx.close()
    print("selfcheck OK")
    return 0


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):  # bảng mã console Windows không in được tiếng Việt
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8")
    if argv[:1] == ["selfcheck"]:
        return selfcheck()
    print(USAGE, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
