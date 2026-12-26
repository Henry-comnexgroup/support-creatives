# Từ TOOL-MUSE (gói MUSE-VIDEO-JELLY, 25/12/2026), backend/engines/dola.py — chỉ các khối muse.py dùng.
"""Các hàm và hằng engine Muse lấy từ engine Dola của TOOL-MUSE (engine Dola không đưa vào tool-muse)."""

from __future__ import annotations

import base64
import json
import os
import re

from .. import files as media

# --- dola.py dòng 122–129: BROWSER_AUTO, BROWSER_LABEL, BROWSER_PATHS
BROWSER_AUTO = ("chrome", "msedge", "chromium")
BROWSER_LABEL = {"chrome": "Chrome", "msedge": "Edge", "chromium": "Chromium"}
BROWSER_PATHS = {
    "chrome": [
        ("ProgramFiles", r"Google\Chrome\Application\chrome.exe"),
        ("ProgramFiles(x86)", r"Google\Chrome\Application\chrome.exe"),
        ("LOCALAPPDATA", r"Google\Chrome\Application\chrome.exe"),
        ("", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
        ("", "/opt/google/chrome/chrome"),
    ],  # tool-muse: Google Chrome cho Linux (image tool-muse)
    "msedge": [
        ("ProgramFiles(x86)", r"Microsoft\Edge\Application\msedge.exe"),
        ("ProgramFiles", r"Microsoft\Edge\Application\msedge.exe"),
        ("LOCALAPPDATA", r"Microsoft\Edge\Application\msedge.exe"),
        ("", "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
    ],
}


# --- dola.py dòng 236–236: DEBUG
DEBUG = os.environ.get("TOOL_MUSE_DEBUG") == "1"  # tool-muse: bản gốc đọc SSP_DEBUG


# --- dola.py dòng 243–253: _dbg, OFFSCREEN_XY, OFFSCREEN_ARGS
def _dbg(*a):
    if DEBUG:
        print("[tool-muse]", *a, flush=True)


# Chạy ẩn kiểu "offscreen" (cách ViraAi cũng dùng: chrome.exe --window-position=-32000,-32000): cửa sổ Chrome thật đặt ngoài mọi
# màn hình (KHÔNG dùng -32000 — Windows coi là toạ độ cửa sổ thu nhỏ). Playwright đã tự thêm --disable-backgrounding-occluded-windows /
# --disable-renderer-backgrounding / --disable-background-timer-throttling nên trang vẫn vẽ, hẹn giờ không chậm (đo 20/10: visible,
# 166 khung/giây). KHÔNG thêm --disable-features=…: Chrome chỉ nhận lần ghi cuối → mất danh sách tính năng Playwright đã tắt
OFFSCREEN_XY = (-16000, -16000)  # SetWindowPos của Windows chặn toạ độ ở ±16000 (đo 20/10) → dùng luôn mốc này cho khớp
OFFSCREEN_ARGS = [f"--window-position={OFFSCREEN_XY[0]},{OFFSCREEN_XY[1]}"]


# --- dola.py dòng 256–276: _webrtc_guard (muse.py chưa dùng; tool-muse sẽ gọi cho nick có proxy)
def _webrtc_guard(profile_dir: str) -> None:
    """Tài khoản có proxy: chặn WebRTC đi đường ngoài proxy. Đo 20/10: trang chỉ thấy IP proxy nhưng WebRTC (STUN) vẫn lộ IP THẬT
    của máy (ứng viên srflx) — một phiên vừa IP proxy vừa IP nhà. Cờ --force-webrtc-ip-handling-policy không còn tác dụng ở Chrome 155;
    thiết lập trong hồ sơ (Default/Preferences → webrtc.ip_handling_policy) thì chặn hẳn. Ghi lúc Chrome chưa mở hồ sơ."""
    path = os.path.join(profile_dir, "Default", "Preferences")
    try:
        with open(path, encoding="utf-8") as fh:
            prefs = json.load(fh)
    except (OSError, ValueError):
        prefs = {}
    want = {"ip_handling_policy": "disable_non_proxied_udp", "multiple_routes_enabled": False, "nonproxied_udp_enabled": False}
    cur = prefs.get("webrtc") if isinstance(prefs.get("webrtc"), dict) else {}
    if all(cur.get(k) == v for k, v in want.items()):
        return
    prefs["webrtc"] = {**cur, **want}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".ssp-tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(prefs, fh, ensure_ascii=False)
    os.replace(tmp, path)


# --- dola.py dòng 560–563: _nav_err
def _nav_err(e) -> bool:
    """Lỗi do trang tự tải lại / chuyển trang đúng lúc đang đọc trang."""
    s = str(e)
    return "Execution context was destroyed" in s or "Cannot find context" in s or "most likely because of a navigation" in s


# --- dola.py dòng 584–587: RotateAccount
class RotateAccount(RuntimeError):
    """Lỗi của riêng tài khoản này (captcha không ai giải, không vào được chế độ Pro) — chưa gửi / chưa tốn điểm:
    hàng đợi chuyển VIDEO sang tài khoản chưa thử."""

    kind = "rotate"


# --- dola.py dòng 596–599: LoggedOut
class LoggedOut(RotateAccount):
    """Dola báo chưa đăng nhập (cookie hết hạn / Dola đăng xuất phiên giữa chừng): hàng đợi đánh dấu tài khoản "Die", bỏ qua tới khi
    dán cookie mới (hoặc Kiểm tra lại thấy sống) và chuyển VIDEO sang tài khoản khác."""

    kind = "logout"


# --- dola.py dòng 620–622: BadInput
class BadInput(RuntimeError):
    """Lỗi của chính câu lệnh / tệp (ảnh không đọc được, thiếu file skill) — đổi tài khoản không giúp gì."""

    kind = "input"


# --- dola.py dòng 636–639: _closed_err
def _closed_err(e) -> bool:
    """Lỗi Playwright vì cửa sổ / trình duyệt đã bị đóng (người dùng bấm X lúc đang xem lô)."""
    return type(e).__name__ == "TargetClosedError" or bool(
        re.search(r"has been closed|Target closed|Browser closed|browser has disconnected|Connection closed|Target crashed", str(e), re.I)
    )


# --- dola.py dòng 658–679: _clean_paste, _csv_json
def _clean_paste(raw: str) -> str:
    """Cookie chép qua Zalo / Telegram / web / Word: khoảng trắng đặc biệt (NBSP…), ký tự vô hình, ngoặc kép cong “ ”,
    khung ```json của tin nhắn → JSON đọc được. Đo 19/10: JSON của extension thụt lề bằng NBSP → json.loads hỏng cả khối."""
    t = re.sub(r"[\u00a0\u2007\u202f\u3000]", " ", str(raw or ""))
    t = re.sub(r"[\u200b-\u200d\u2060\ufeff]", "", t).replace("\u201c", '"').replace("\u201d", '"').replace("\u201e", '"')
    return re.sub(r"^\s*```[a-zA-Z]*\s*|\s*```\s*$", "", t).strip()


def _csv_json(raw: str):
    """Cookie JSON chép từ ô Excel / file CSV: bọc trong "…" và mọi dấu " bị nhân đôi ([{""domain"":"".dola.com"",…}]")
    → đối tượng JSON; không phải dạng đó → None. Đo 18/10: Nick #12 dán dạng này, tool đọc ra 1 "cookie" rác → báo chưa đăng nhập."""
    t = (raw or "").strip()
    if '""' not in t:
        return None
    if t[:2] in ('"[', '"{'):
        t = t[1:]
    if t[-2:] in (']"', '}"'):
        t = t[:-1]
    try:
        return json.loads(t.replace('""', '"'))
    except ValueError:
        return None


# --- dola.py dòng 793–806: find_browser
def find_browser(want: str = "auto") -> tuple:
    """→ (loại, đường dẫn exe | None). Tìm Chrome / Edge cài trên máy theo thứ tự; không thấy → Chromium kèm Playwright."""
    want = (want or "auto").lower()
    order = BROWSER_AUTO if want == "auto" else (want, "chromium")
    for kind in order:
        for env, rel in BROWSER_PATHS.get(kind, []):
            if env and not os.environ.get(env):
                continue
            path = os.path.join(os.environ[env], rel) if env else rel
            if os.path.isfile(path):
                return kind, path
        if kind == "chromium":
            break
    return "chromium", None


# --- dola.py dòng 1980–1990: DolaEngine._video_base
def _video_base(task: dict, settings: dict, prompt: str) -> str:
    """Phần đầu tên tệp video. Task từ Thư mục kịch bản (refSet = tên thư mục con) → tên thư mục đó, để các video cùng
    thư mục đứng cạnh nhau; bản khách thêm tên đăng nhập (settings.nameTag). Không có thư mục → câu lệnh rút gọn như cũ.
    Phần sau luôn là -<ngày giờ>-v<n> để không trùng tên khi một thư mục ra nhiều video / chạy lại."""
    folder = media.safe_name((task or {}).get("refSet") or "", 60)
    if not folder:
        return media.slug(prompt)
    tag = media.safe_name((settings or {}).get("nameTag") or "", 24)
    return f"{folder}-{tag}" if tag else folder


# --- dola.py dòng 2004–2018: DolaEngine._materialize
def _materialize(src: str, tmpdir: str, i: int) -> str:
    """Ảnh tham chiếu (data URL hoặc đường dẫn) → file trên máy để đính kèm."""
    if isinstance(src, str) and src.startswith("data:"):
        m = re.match(r"data:(image/[a-z+]+);base64,(.+)$", src, re.S)
        if not m:
            raise RuntimeError("Ảnh tham chiếu không đọc được (chỉ nhận JPG/PNG/WEBP).")
        ext = {"image/png": ".png", "image/webp": ".webp"}.get(m.group(1), ".jpg")
        path = os.path.join(tmpdir, f"anh-{i}{ext}")
        with open(path, "wb") as fh:
            fh.write(base64.b64decode(m.group(2)))
        return path
    if isinstance(src, str) and os.path.isfile(src):
        return src
    raise RuntimeError("Không thấy file ảnh tham chiếu trên máy.")


# --- tool-muse: thay phần dò tiến trình bằng PowerShell / ctypes của bản Windows
def profile_pids(profile_dir: str, proc_root: str = "/proc") -> list:
    """Mã tiến trình đang mở hồ sơ Chrome này (dòng lệnh có --user-data-dir=<hồ sơ>). Không có /proc (Windows) → []."""
    want = os.path.normpath(profile_dir)
    try:
        names = os.listdir(proc_root)
    except OSError:
        return []
    pids = []
    for name in names:
        if not name.isdigit():
            continue
        try:
            with open(os.path.join(proc_root, name, "cmdline"), "rb") as fh:
                args = fh.read().decode("utf-8", "replace").split("\0")
        except OSError:
            continue  # tiến trình vừa thoát, hoặc không đọc được
        dirs = [a.split("=", 1)[1] for a in args if a.startswith("--user-data-dir=")]
        if any(os.path.normpath(d) == want for d in dirs):
            pids.append(int(name))
    return pids


def avail_mb(default: int = 4096, meminfo: str = "/proc/meminfo") -> int:
    """RAM trống (MB) từ dòng MemAvailable của /proc/meminfo; không đọc được → default."""
    try:
        with open(meminfo, encoding="ascii") as fh:
            for line in fh:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) // 1024
    except (OSError, ValueError, IndexError):
        pass
    return default
