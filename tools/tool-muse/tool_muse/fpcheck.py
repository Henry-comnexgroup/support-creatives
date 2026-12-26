"""Chrome của một nick cho trang web thấy gì (antidetect-audit F4): `python -m tool_muse fpcheck --account gmail-1`.

Mở Chrome đúng như một lô của nick (hồ sơ, proxy, múi giờ, ngôn ngữ; cửa sổ ngoài màn hình), ở about:blank, không bao giờ vào
muse.ai, đọc canvas (vẽ hai lần), WebGL, navigator, màn hình, múi giờ, ngôn ngữ, rồi in JSON. Cùng dạng với
`python -m app.tools.fpcheck` của app, để so Chrome với Firefox của profile. Không in cookie, proxy hay mật khẩu.

Nick đang chạy lô thì Chrome không mở được hồ sơ đang dùng: lệnh báo lỗi, chờ lô xong rồi chạy lại.
"""

from __future__ import annotations

import hashlib
import json
import os
from typing import Any

from .files import data_dir

# Chép từ app/modules/browser_runtime/fpcheck.py (project riêng, không import chéo), thêm ngôn ngữ trong navigator.
PROBE = """() => {
  const draw = () => {
    const canvas = document.createElement('canvas');
    canvas.width = 240;
    canvas.height = 60;
    const ctx = canvas.getContext('2d');
    ctx.textBaseline = 'top';
    ctx.font = '16px Arial';
    ctx.fillStyle = '#f60';
    ctx.fillRect(100, 1, 62, 20);
    ctx.fillStyle = '#069';
    ctx.fillText('Cwm fjordbank glyphs vext quiz', 2, 15);
    ctx.fillStyle = 'rgba(102, 204, 0, 0.7)';
    ctx.fillText('Cwm fjordbank glyphs vext quiz', 4, 17);
    return canvas.toDataURL();
  };
  const gl = document.createElement('canvas').getContext('webgl');
  const info = gl && gl.getExtension('WEBGL_debug_renderer_info');
  const webgl = gl ? {
    vendor: gl.getParameter(info ? info.UNMASKED_VENDOR_WEBGL : gl.VENDOR),
    renderer: gl.getParameter(info ? info.UNMASKED_RENDERER_WEBGL : gl.RENDERER),
  } : null;
  return {
    canvas: [draw(), draw()],
    webgl,
    navigator: {
      userAgent: navigator.userAgent,
      platform: navigator.platform,
      hardwareConcurrency: navigator.hardwareConcurrency,
      webdriver: navigator.webdriver,
      languages: Array.from(navigator.languages || []),
    },
    screen: {width: screen.width, height: screen.height, devicePixelRatio: window.devicePixelRatio},
    timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
  };
}"""


def _digest(image: str) -> str:
    return hashlib.sha256(image.encode()).hexdigest()[:16]


def report(raw: dict[str, Any]) -> dict[str, Any]:
    """Kết quả in ra: ảnh canvas thay bằng hash, cờ canvas đứng yên, cờ user agent của Chrome headless."""
    hashes = [_digest(str(image)) for image in raw.get("canvas") or []]
    out = {key: value for key, value in raw.items() if key != "canvas"}
    out["canvas"] = hashes
    out["canvas_stable"] = len(hashes) > 1 and len(set(hashes)) == 1
    out["headless_user_agent"] = "HeadlessChrome" in str((raw.get("navigator") or {}).get("userAgent") or "")
    return out


def load_account(account_id: str) -> dict[str, Any] | None:
    """Nick trong accounts.json của thư mục dữ liệu, gói như runner gói cho engine; None khi không có."""
    path = os.path.join(data_dir(), "accounts.json")
    try:
        with open(path, encoding="utf-8") as fh:
            accounts = json.load(fh)
    except (OSError, ValueError):
        return None
    items = accounts.get("accounts") or [] if isinstance(accounts, dict) else []  # {"accounts": [...]}, như runner ghi
    acc = next((a for a in items if isinstance(a, dict) and a.get("id") == account_id), None)
    if acc is None:
        return None
    return {
        "id": acc["id"],
        "email": acc["id"],
        "cookies": acc.get("cookies") or "",
        "proxy": acc.get("proxy") or {},
        "timezone": acc.get("timezone") or None,
        "locale": acc.get("locale") or None,
    }


def run(account: dict[str, Any]) -> dict[str, Any]:
    from playwright.sync_api import sync_playwright

    from .engine.muse import MuseEngine

    engine = MuseEngine({"browser": os.environ.get("TOOL_MUSE_BROWSER") or "auto"}, None)
    with sync_playwright() as p:
        ctx = engine._launch(p, account, headless=True)  # như một lô: cửa sổ ngoài màn hình
        try:
            page = ctx.new_page()
            page.goto("about:blank")
            return report(page.evaluate(PROBE))
        finally:
            ctx.close()
