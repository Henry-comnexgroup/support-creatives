# Từ TOOL-MUSE (gói MUSE-VIDEO-JELLY, 25/12/2026), backend/engines/dola.py (chỉ các khối muse.py dùng) — chép nguyên văn; phần sửa nằm ở các commit sau.
"""Các hàm và hằng engine Muse lấy từ engine Dola của TOOL-MUSE (engine Dola không đưa vào tool-muse)."""

from __future__ import annotations

import base64
import json
import os
import re
import threading
import time

from .. import media


# --- dola.py dòng 122–129: BROWSER_AUTO, BROWSER_LABEL, BROWSER_PATHS
BROWSER_AUTO = ("chrome", "msedge", "chromium")
BROWSER_LABEL = {"chrome": "Chrome", "msedge": "Edge", "chromium": "Chromium"}
BROWSER_PATHS = {
    "chrome": [("ProgramFiles", r"Google\Chrome\Application\chrome.exe"), ("ProgramFiles(x86)", r"Google\Chrome\Application\chrome.exe"),
               ("LOCALAPPDATA", r"Google\Chrome\Application\chrome.exe"), ("", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")],
    "msedge": [("ProgramFiles(x86)", r"Microsoft\Edge\Application\msedge.exe"), ("ProgramFiles", r"Microsoft\Edge\Application\msedge.exe"),
               ("LOCALAPPDATA", r"Microsoft\Edge\Application\msedge.exe"), ("", "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge")],
}


# --- dola.py dòng 236–236: DEBUG
DEBUG = os.environ.get("SSP_DEBUG") == "1"


# --- dola.py dòng 243–253: _dbg, OFFSCREEN_XY, OFFSCREEN_ARGS
def _dbg(*a):
    if DEBUG:
        print("[dola]", *a, flush=True)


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
        with open(path, "r", encoding="utf-8") as fh:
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



# --- dola.py dòng 278–419: cửa sổ ngoài màn hình (riêng Windows): _remember_user_window, _give_back_focus, _hide_offscreen_windows…
_USER_FG = [0]  # cửa sổ người dùng đang dùng (không phải Chrome ngoài màn hình của tool) — trả focus về đây
_PEEK_BACK = [0]  # cửa sổ người dùng đang dùng NGAY TRƯỚC khi bấm xem cửa sổ Chrome của lô — ẩn lại thì trả focus về đây


def _is_offscreen(h) -> bool:
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    r = wintypes.RECT()
    if not h or not user32.GetWindowRect(h, ctypes.byref(r)) or r.left <= -31000:  # -32000 = cửa sổ đang thu nhỏ → không tính
        return False
    # nằm HẲN phía trên-bên trái toàn bộ vùng các màn hình (SM_X/YVIRTUALSCREEN) — cùng hệ toạ độ với GetWindowRect nên đúng ở mọi
    # mức phóng to (đo 20/10: màn hình 150% báo -16000 thành -10667)
    vx, vy = user32.GetSystemMetrics(76), user32.GetSystemMetrics(77)
    return r.right <= vx and r.bottom <= vy


def _remember_user_window() -> None:
    """Gọi ngay TRƯỚC khi mở Chrome ngoài màn hình: nhớ cửa sổ người dùng đang dùng để trả focus lại."""
    if os.name != "nt":
        return
    import ctypes
    h = ctypes.windll.user32.GetForegroundWindow()
    if h and not _is_offscreen(h):
        _USER_FG[0] = h


def _force_foreground(target) -> bool:
    """Đưa cửa sổ target lên giữ focus. Windows chỉ cho đổi khi gắn luồng nhập với cửa sổ đang giữ focus (luồng này phải có hàng đợi
    tin thì AttachThreadInput mới nhận)."""
    import ctypes
    from ctypes import wintypes
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    fg = user32.GetForegroundWindow()
    user32.PeekMessageW(ctypes.byref(wintypes.MSG()), None, 0, 0, 0)
    me = kernel32.GetCurrentThreadId()
    others = {user32.GetWindowThreadProcessId(fg, None) if fg else 0, user32.GetWindowThreadProcessId(target, None)} - {me, 0}
    for t in others:
        user32.AttachThreadInput(me, t, True)
    try:
        user32.BringWindowToTop(target)
        user32.SetForegroundWindow(target)
    finally:
        for t in others:
            user32.AttachThreadInput(me, t, False)
    return user32.GetForegroundWindow() == target


def _give_back_focus() -> None:
    """Chrome mới mở giành focus (đo 20/10: cửa sổ ngoài màn hình thành cửa sổ đang gõ phím — gõ gì cũng vào Dola) → trả focus về
    cửa sổ người dùng đang dùng. Gắn luồng nhập với cửa sổ đang giữ focus thì Windows mới cho đổi."""
    if os.name != "nt":
        return
    import ctypes
    user32 = ctypes.windll.user32
    fg, back = user32.GetForegroundWindow(), _USER_FG[0]
    if not fg or not _is_offscreen(fg) or not back or back == fg or not user32.IsWindow(back) or _is_offscreen(back):
        return
    _force_foreground(back)


def _offscreen_windows() -> list:
    """Cửa sổ Chrome (đang "hiện" với Windows) nằm ngoài màn hình = cửa sổ chạy ẩn của tool."""
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(h, _l):
        cls = ctypes.create_unicode_buffer(64)
        user32.GetClassNameW(h, cls, 64)
        if cls.value == "Chrome_WidgetWin_1" and user32.IsWindowVisible(h) and _is_offscreen(h):
            found.append(h)
        return True
    user32.EnumWindows(visit, 0)
    return found


_TB = threading.local()  # ITaskbarList của từng luồng (COM)


def _taskbar(op: str, h) -> bool:
    """ITaskbarList.AddTab / DeleteTab: thêm / gỡ nút taskbar của cửa sổ mà KHÔNG giấu-hiện cửa sổ. Đo 20/10: cách cũ (SW_HIDE rồi
    hiện lại) lúc Chrome đang giữ focus làm Windows chuyển focus sang cửa sổ ngay dưới — thường là tool → "cứ bị focus lại vào app"."""
    import ctypes
    from ctypes import wintypes, POINTER, c_void_p, HRESULT, WINFUNCTYPE

    class GUID(ctypes.Structure):
        _fields_ = [("a", ctypes.c_ulong), ("b", ctypes.c_ushort), ("c", ctypes.c_ushort), ("d", ctypes.c_ubyte * 8)]

    ole32 = ctypes.windll.ole32
    obj = getattr(_TB, "obj", None)
    if obj is None:
        ole32.CoInitializeEx(None, 2)  # đã khởi tạo kiểu khác trong luồng này thì vẫn dùng được
        clsid, iid = GUID(), GUID()
        ole32.CLSIDFromString(ctypes.c_wchar_p("{56FDF344-FD6D-11d0-958A-006097C9A090}"), ctypes.byref(clsid))
        ole32.CLSIDFromString(ctypes.c_wchar_p("{56FDF342-FD6D-11d0-958A-006097C9A090}"), ctypes.byref(iid))
        obj = c_void_p()
        if ole32.CoCreateInstance(ctypes.byref(clsid), None, 1, ctypes.byref(iid), ctypes.byref(obj)) != 0 or not obj.value:
            return False
        WINFUNCTYPE(HRESULT, c_void_p)(ctypes.cast(obj, POINTER(POINTER(c_void_p)))[0][3])(obj)  # HrInit
        _TB.obj = obj
    vt = ctypes.cast(obj, POINTER(POINTER(c_void_p)))[0]
    return WINFUNCTYPE(HRESULT, c_void_p, wintypes.HWND)(vt[4 if op == "add" else 5])(obj, h) == 0


def _hide_from_taskbar(hwnds) -> int:
    """Bỏ khỏi thanh taskbar / Alt+Tab mà vẫn "đang hiện" với Chrome (thu nhỏ / ẩn hẳn thì Chrome ngừng vẽ trang): kiểu cửa sổ
    WS_EX_TOOLWINDOW (lần hiện sau không có nút) + gỡ nút hiện có bằng ITaskbarList — KHÔNG giấu / hiện cửa sổ (không đổi focus)."""
    import ctypes
    user32 = ctypes.windll.user32
    GWL_EXSTYLE, WS_EX_TOOLWINDOW, WS_EX_APPWINDOW = -20, 0x80, 0x40000
    done = 0
    for h in hwnds:
        style = user32.GetWindowLongW(h, GWL_EXSTYLE)
        if style & WS_EX_TOOLWINDOW:
            continue
        user32.SetWindowLongW(h, GWL_EXSTYLE, (style | WS_EX_TOOLWINDOW) & ~WS_EX_APPWINDOW)
        try:
            _taskbar("delete", h)
        except Exception as e:  # noqa: BLE001
            _dbg("không gỡ được nút taskbar:", e)
        done += 1
    return done


def _hide_offscreen_windows(timeout: float = 4.0) -> int:
    """Ngay sau khi mở Chrome ngoài màn hình: ẩn cửa sổ khỏi taskbar, trả focus cho cửa sổ người dùng, rồi bật luồng canh nền
    (_watch_offscreen) cho các cửa sổ hiện chậm / Chrome tạo thêm sau. → số cửa sổ đã xử lý lần này."""
    if os.name != "nt":
        return 0
    done = 0
    t_end = time.time() + timeout
    while True:
        done += _hide_from_taskbar(_offscreen_windows())
        if done or time.time() > t_end:
            _give_back_focus()
            _watch_offscreen()
            return done
        time.sleep(0.3)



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
    return type(e).__name__ == "TargetClosedError" or bool(re.search(
        r"has been closed|Target closed|Browser closed|browser has disconnected|Connection closed|Target crashed", str(e), re.I))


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
@staticmethod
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
@staticmethod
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
