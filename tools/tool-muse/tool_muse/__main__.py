"""python -m tool_muse serve | selfcheck | fpcheck --account <id>

serve      bật bộ chạy nền và API (cần SC_TOOL_MUSE_TOKEN; xem SPEC-tool-muse.md, "Cấu hình").
selfcheck  mở Chrome như một lô (cửa sổ thật đặt ngoài màn hình), vào about:blank, in phiên bản. Không vào muse.ai,
           không cần nick hay token: soát image và máy có Chrome chạy được không. Trên Linux cần màn hình X; lệnh
           docker compose exec không có, nên chạy `xvfb-run -a python -m tool_muse selfcheck`.
fpcheck    Chrome của một nick cho trang web thấy gì (antidetect-audit F4), ở about:blank, không vào muse.ai; in JSON.
           Chạy `xvfb-run -a python -m tool_muse fpcheck --account gmail-1`.
"""

from __future__ import annotations

import os
import sys

USAGE = "Dùng: python -m tool_muse serve | selfcheck | fpcheck --account <id>"
NO_DISPLAY = "selfcheck cần màn hình X (lô mở cửa sổ thật như việc thật): chạy `xvfb-run -a python -m tool_muse selfcheck`"


def needs_display() -> bool:
    """Linux không có DISPLAY: Chrome cửa sổ thật không lên được (việc thật chạy dưới xvfb-run trong CMD của image)."""
    return sys.platform.startswith("linux") and not os.environ.get("DISPLAY")


def selfcheck() -> int:
    if needs_display():
        print(NO_DISPLAY, file=sys.stderr)
        return 2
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


def fpcheck(argv: list[str]) -> int:
    import json

    from . import fpcheck as probe

    if len(argv) != 2 or argv[0] != "--account" or not argv[1]:
        print("fpcheck cần --account <mã nick>, ví dụ: fpcheck --account gmail-1", file=sys.stderr)
        return 2
    account = probe.load_account(argv[1])
    if account is None:
        print(f"Không có nick {argv[1]} trong dữ liệu của tool-muse.", file=sys.stderr)
        return 1
    if needs_display():
        print(NO_DISPLAY.replace("selfcheck", "fpcheck --account " + argv[1]), file=sys.stderr)
        return 2
    try:
        result = probe.run(account)
    except Exception as e:  # noqa: BLE001 — hồ sơ đang dùng (nick chạy lô), proxy chết...: báo, không in dấu vết
        print(f"Lỗi: {str(e).splitlines()[0][:200]}", file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def serve() -> int:
    from .config import ConfigError, load_config
    from .server import serve as run

    try:
        cfg = load_config()
    except ConfigError as e:
        print("tool-muse không chạy:", e, file=sys.stderr)
        return 2
    run(cfg)
    return 0


def main(argv: list[str]) -> int:
    for stream in (sys.stdout, sys.stderr):  # bảng mã console Windows không in được tiếng Việt
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8")
    if argv[:1] == ["selfcheck"]:
        return selfcheck()
    if argv[:1] == ["serve"]:
        return serve()
    if argv[:1] == ["fpcheck"]:
        return fpcheck(argv[1:])
    print(USAGE, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
