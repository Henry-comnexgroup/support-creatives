# Từ TOOL-MUSE (gói MUSE-VIDEO-JELLY, 25/12/2026), mcp/runner.py — chép nguyên văn; phần sửa nằm ở các commit sau.
# -*- coding: utf-8 -*-
"""Bộ chạy nền tạo video (không giao diện) — dùng chung engine của Seedance Studio Pro, phục vụ MCP server (seedance_mcp.py).

Chạy:   python runner.py serve                      (tiến trình nền; MCP server tự bật nếu chưa chạy)
        python runner.py submit-folder <thư mục> [--project TÊN] [--duration 10] [--ratio 9:16] [--out-dir <thư mục lưu>]
        python runner.py status
        python runner.py dashboard                  (bật bộ chạy nếu chưa chạy rồi mở web theo dõi trên trình duyệt)

- API nội bộ http://127.0.0.1:8765 (đổi bằng biến môi trường SSP_RUNNER_PORT): /health /accounts /jobs /folder /cancel /retry
- Web theo dõi http://127.0.0.1:8765/ (dashboard.html cạnh tệp này): tiến độ từng video, video đã xong (xem / tải ngay), tài khoản
  (dán cookie Muse, kiểm phiên, mở trình duyệt, xem trực tiếp tab đang chạy), nhật ký. Chỉ nhận yêu cầu của chính máy này (Host
  127.0.0.1 / localhost); POST phải là application/json → trang web lạ mở trên trình duyệt không gửi việc / đọc cookie được.
- Hàng việc lưu ở %APPDATA%\\SeedanceStudio\\mcp\\jobs.json → tắt / bật lại vẫn chạy tiếp; việc đang chạy dở được dò lại trong thread cũ.
- Tài khoản Meta Muse lấy từ hai nơi: state.json của tool (đọc lại khi tệp đổi — dán cookie mới trong tool là bộ chạy dùng luôn) và
  tài khoản dán trên web theo dõi (%APPDATA%\\SeedanceStudio\\mcp\\accounts.json — máy không cài tool, VD máy nhân viên).
- Hồ sơ Chrome riêng "mcp-<id tài khoản>" → mở tool cùng lúc không tranh hồ sơ.
- Video lưu như tool: <thư mục video>\\<dự án>\\<thư mục cảnh>-<ngày giờ>.mp4 (hoặc out_dir gửi kèm việc); thư mục S<n>_v<k>c<j>-…
  → mỗi mẫu v<k> ghép thành một video tổng.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import subprocess
import sys
import threading
import time
import traceback
import urllib.parse
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)
_MCP_DIR = os.path.dirname(os.path.abspath(__file__))
if _MCP_DIR not in sys.path:
    sys.path.insert(0, _MCP_DIR)
from bridges import PORT_FIRST, PORT_LAST, BridgePool, parse_line, port_free  # noqa: E402  cầu nối proxy riêng từng nick (21/12)

from backend import media, refsets  # noqa: E402
from backend.state import StateStore, data_dir, default_video_dir  # noqa: E402

VERSION = "1.1.0"
HOST = "127.0.0.1"
PORT = int(os.environ.get("SSP_RUNNER_PORT") or 8765)
HOME = os.path.join(data_dir(), "mcp")
JOBS_PATH = os.path.join(HOME, "jobs.json")
ACCOUNTS_PATH = os.path.join(HOME, "accounts.json")
LOG_PATH = os.path.join(HOME, "runner.log")
MUSE_LOG = os.path.join(data_dir(), "logs", "muse.log")
DASH_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dashboard.html")
LOCAL_HOSTS = ("127.0.0.1", "localhost")
BATCH_MAX = 12                 # việc tối đa một lô / tài khoản (engine gửi museParallel cùng lúc rồi gom kết quả)
TOOLFAIL_DELAY = 20 * 60       # Muse lỗi công cụ video sau các lần nhắn trong lô → chờ rồi tạo lại trong thread cũ
TOOLFAIL_ROUNDS = 4
RETRY_DELAY = 120              # lỗi khác (đã có thread) → thử lại trong thread cũ sau 2 phút
MAX_ATTEMPTS = 4
ACCOUNT_COOLDOWN = 6 * 3600    # tài khoản đăng xuất → bỏ qua 6 giờ (dán cookie mới là dùng lại ngay)
META_PATH = os.path.join(HOME, "account_meta.json")  # 21/12: ghi chú + mốc hết lượt của từng tài khoản (lưu đĩa, bật lại bộ chạy không quên)
DEFAULT_PROXY = {"scheme": "socks5", "host": "127.0.0.1", "port": 1081}  # cầu nối proxy Mỹ (tools/muse_proxy.py) → tài khoản mới tự gắn
AUTO_CHECK_EVERY = 12 * 3600   # tự kiểm phiên tài khoản rảnh khi lần kiểm cuối quá 12 giờ
AUTO_CHECK_SCAN = 10 * 60      # dò mỗi 10 phút, mỗi lần kiểm tối đa 1 tài khoản
# Muse báo hết lượt: "try again in 5 hours", "reached its video limit for the last 24 hours", "weekly limit"…
LIMIT_IN_RE = re.compile(r"(?:try again|available again|resets?|come back|wait)\D{0,25}?in\s+(?:about\s+|around\s+)?(\d+(?:\.\d+)?)\s*(minute|min|hour|hr|day)s?", re.I)
LIMIT_WEEK_RE = re.compile(r"week|7[\s-]?days?|seven days", re.I)
LIMIT_DAY_RE = re.compile(r"24[\s-]?hours?|daily|today|tomorrow|per day|a day", re.I)
VARIANT_RE = re.compile(r"_v(\d+)c(\d+)(?:[-_]|$)", re.I)
# 29/10: Muse từ chối "mềm" ("I couldn't generate that version…") → engine tưởng công cụ lỗi, nhắn lại thì "I can't rerun that same…"
# → thread đó không bao giờ ra video: coi là từ chối (gửi lại phải mở thread mới), không xếp lại vào thread cũ
SOFT_REFUSAL_RE = re.compile(r"can['’]t (re-?run|run|retry|make|generate|post|create|produce|do|repeat)( that| this| the)? (same|exact)|"
                             r"as (it was )?(described|briefed)|isn['’]t one i can|my answer hasn['’]t changed|"
                             r"without the (printed|bare|hairy)|can['’]t (help|create|generate|make) (with )?that", re.I)


def log(*a) -> None:
    line = time.strftime("%d/%m %H:%M:%S ") + " ".join(str(x) for x in a)
    try:
        os.makedirs(HOME, exist_ok=True)
        if os.path.exists(LOG_PATH) and os.path.getsize(LOG_PATH) > 2_000_000:
            os.replace(LOG_PATH, LOG_PATH + ".1")
        with open(LOG_PATH, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except OSError:
        pass
    try:
        print(line, flush=True)
    except Exception:  # noqa: BLE001
        pass


def _atomic_write(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(path + ".tmp", path)


def provider_of(acc: dict) -> str:
    p = str(acc.get("provider") or "").lower()
    if p:
        return p
    c = str(acc.get("cookies") or "")
    return "muse" if ("muse.ai" in c or "hatch_" in c) else "dola"


def _file_of(uri: str) -> str:
    """file:///C:/… (ảnh thu nhỏ engine lưu) → đường dẫn trên máy; khác → ""."""
    if not str(uri or "").startswith("file:"):
        return ""
    return urllib.request.url2pathname(urllib.parse.urlparse(uri).path)


def _mid(key: str) -> str:
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:12]


def _cookie_count(raw: str) -> int:
    """Số cookie muse.ai đọc được từ chuỗi dán (cùng bộ đọc của engine)."""
    try:
        from backend.engines.muse import parse_cookies
        return len(parse_cookies(raw or ""))
    except Exception:  # noqa: BLE001
        return 0


def _ck(raw: str) -> str:
    """Dấu vân tay của chuỗi cookie (không lưu cookie ra tệp khác)."""
    return hashlib.sha1(str(raw or "").encode("utf-8")).hexdigest()[:16]


def _sess_id(raw: str) -> str:
    """Dấu vân tay phiên đăng nhập muse.ai (cookie hatch_sess) → phát hiện dán trùng một nick hai lần."""
    try:
        from backend.engines.muse import parse_cookies
        for c in parse_cookies(raw or ""):
            if str(c.get("name") or "") == "hatch_sess" and c.get("value"):
                return hashlib.sha1(str(c["value"]).encode("utf-8")).hexdigest()[:16]
    except Exception:  # noqa: BLE001
        pass
    return ""


def limit_until(msg: str, now: float) -> tuple:
    """Lời Muse báo hết lượt → (mở lại lúc, loại limit). Không rõ thì tạm 24 giờ (sửa tay được trên web)."""
    m = LIMIT_IN_RE.search(msg or "")
    if m:
        n, u = float(m.group(1)), m.group(2).lower()
        sec = n * 60 if u.startswith("min") else n * 3600 if u.startswith(("hour", "hr")) else n * 86400
        return now + max(300.0, sec), "Muse hẹn giờ"
    if LIMIT_WEEK_RE.search(msg or ""):
        return now + 7 * 86400, "limit tuần"
    if LIMIT_DAY_RE.search(msg or ""):
        return now + 86400, "limit 24 giờ"
    return now + 86400, "chưa rõ loại limit, tạm 24 giờ"


def _bridge_up(host: str = "127.0.0.1", port: int = 1081) -> bool:
    import socket
    try:
        with socket.create_connection((host, int(port)), timeout=1.5):
            return True
    except OSError:
        return False


def _reveal(path: str, select: bool) -> None:
    """Mở thư mục trong Explorer (select=True: chọn sẵn tệp)."""
    path = os.path.normpath(path)
    if os.name == "nt":
        if select:
            subprocess.Popen(["explorer", "/select,", path])
        else:
            os.startfile(path)  # noqa: S606
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", os.path.dirname(path) if select else path])


class Runner:
    def __init__(self) -> None:
        self.store = StateStore()
        self.cfg = self.store.config()
        from backend.engines import make_engine
        self.engine = make_engine(self.cfg.get("engine") or "dola", self.cfg, self.store)
        # MultiEngine thiếu Muse (thiếu playwright → engine mô phỏng / lỗi import) → KHÔNG chạy: việc Muse sẽ rơi vào engine khác
        self.muse_ok = "muse" in (getattr(self.engine, "_engines", None) or {})
        self.ffmpeg = media.find_ffmpeg(self.cfg.get("ffmpeg") or "") or (os.path.join(APP_DIR, "bin", "ffmpeg.exe") if os.path.exists(os.path.join(APP_DIR, "bin", "ffmpeg.exe")) else "")
        media.set_thumb_dir(os.path.join(data_dir(), "blobs", "thumbs"))
        self.lock = threading.RLock()
        self.jobs: dict = {}
        self.merges: dict = {}
        self.busy: dict = {}          # id tài khoản → id lô đang chạy
        self.cancels: dict = {}       # id việc → Event
        self.meta: dict = {}          # id tài khoản → {note, cool:{until, reason, kind, msg, at, ck, n}} (account_meta.json)
        self.cool: dict = {}          # id tài khoản → {until, reason, kind (quota|logout|manual), msg, at, ck, n}
        self._last_autocheck = 0.0
        self.checks: dict = {}        # id tài khoản → kết quả kiểm phiên gần nhất {running, status, message, at}
        self.merging: set = set()
        self.local: list = []         # tài khoản dán trên web theo dõi (accounts.json)
        self.rev = 0                  # tăng mỗi lần hàng việc đổi → web theo dõi chỉ tải lại khi có thay đổi
        self._dirty = False
        self.bridges = BridgePool(log)
        self._load()
        self._load_local()
        self._load_meta()
        self._start_bridges()

    # ------------------------------------------------------------------ ghi chú + mốc hết lượt (account_meta.json)
    def _load_meta(self) -> None:
        try:
            with open(META_PATH, encoding="utf-8") as fh:
                self.meta = json.load(fh).get("accounts") or {}
        except (OSError, ValueError):
            self.meta = {}
        now = time.time()
        self.cool = {aid: dict(m["cool"]) for aid, m in self.meta.items() if isinstance(m.get("cool"), dict) and (m["cool"].get("until") or 0) > now}
        if self.cool:
            log("nhớ lại", len(self.cool), "tài khoản đang nghỉ (hết lượt / hết phiên)")

    def _save_meta(self) -> None:
        with self.lock:
            for aid in list(self.meta):
                self.meta[aid].pop("cool", None)
            for aid, c in self.cool.items():
                self.meta.setdefault(aid, {})["cool"] = c
            self.meta = {k: v for k, v in self.meta.items() if v}
            text = json.dumps({"version": VERSION, "accounts": self.meta}, ensure_ascii=False, indent=1)
        _atomic_write(META_PATH, text)

    def _cooling(self, a: dict) -> dict:
        """Mốc nghỉ còn hiệu lực của tài khoản: hết lượt / đặt tay giữ tới hạn; hết phiên thì dán cookie mới là hết nghỉ."""
        c = self.cool.get(a["id"])
        if not c or (c.get("until") or 0) <= time.time():
            return {}
        if c.get("kind") == "logout" and c.get("ck") != _ck(a.get("cookies")):
            return {}
        return c

    def set_cool(self, aid: str, until: float, reason: str, kind: str, msg: str = "", cookies: str = "", n=None) -> None:
        with self.lock:
            self.cool[aid] = {"until": until, "reason": reason, "kind": kind, "msg": str(msg or "")[:600], "at": time.time(),
                              "ck": _ck(cookies), "n": n}
        self._save_meta()

    def clear_cool(self, aid: str, kinds=None) -> None:
        with self.lock:
            c = self.cool.get(aid)
            if c and (kinds is None or c.get("kind") in kinds):
                self.cool.pop(aid, None)
        self._save_meta()

    def set_limit(self, aid: str, until) -> dict:
        """Web theo dõi: "Dùng lại ngay" (until 0) hoặc "Hết lượt tới…" (until = epoch giây)."""
        acc = self._find_acc(aid)
        until = float(until or 0)
        if until <= time.time():
            self.clear_cool(aid)
            log("dùng lại ngay", acc.get("name"))
            return {"ok": True, "message": f"{acc.get('name')} dùng lại ngay."}
        self.set_cool(aid, until, "đặt tay", "manual", cookies=acc.get("cookies"), n=(self.cool.get(aid) or {}).get("n"))
        log("đặt hết lượt tới", time.strftime("%d/%m %H:%M", time.localtime(until)), acc.get("name"))
        return {"ok": True, "message": f"{acc.get('name')} nghỉ tới {time.strftime('%d/%m %H:%M', time.localtime(until))}."}

    def _done_since(self, aid: str, t0: float) -> int:
        with self.lock:
            return sum(1 for j in self.jobs.values() if j.get("accountId") == aid and j["status"] == "done" and (j.get("finishedAt") or 0) >= t0)

    # ------------------------------------------------------------------ lưu / nạp
    def _load(self) -> None:
        try:
            with open(JOBS_PATH, encoding="utf-8") as fh:
                d = json.load(fh)
            self.jobs = {j["id"]: j for j in d.get("jobs") or []}
            self.merges = d.get("merges") or {}
        except (OSError, ValueError):
            self.jobs, self.merges = {}, {}
        n = 0
        for j in self.jobs.values():  # bộ chạy tắt giữa chừng → việc đang chạy: dò / tạo lại trong thread cũ (không tạo trùng)
            if j["status"] == "running":
                j.update(status="queued", stage="Bộ chạy khởi động lại — dò lại thread đã gửi", accountId=j.get("accountId"), holdUntil=0)
                n += 1
        if n:
            log("khôi phục", n, "việc đang chạy dở")
            self._dirty = True

    def save(self, force: bool = False) -> None:
        with self.lock:
            if not (self._dirty or force):
                return
            text = json.dumps({"version": VERSION, "jobs": list(self.jobs.values()), "merges": self.merges}, ensure_ascii=False)
            self._dirty = False
        _atomic_write(JOBS_PATH, text)

    def touch(self) -> None:
        self._dirty = True
        self.rev += 1

    # ------------------------------------------------------------------ tài khoản
    def tool_state(self) -> dict:
        """state.json của tool — chỉ đọc lại khi tệp đổi (6 MB, vòng lặp chạy mỗi 2 giây)."""
        p = getattr(self.store, "state_path", "")
        try:
            mt = os.path.getmtime(p) if p else 0
        except OSError:
            mt = 0
        if mt and getattr(self, "_st_mtime", None) == mt and getattr(self, "_st", None) is not None:
            return self._st
        try:
            self._st = self.store.load() or {}
            self._st_mtime = mt
        except Exception:  # noqa: BLE001
            self._st = getattr(self, "_st", None) or {}
        return self._st

    def all_accounts(self) -> list:
        """Mọi tài khoản Meta Muse, kèm _src ("tool" | "web") và _no (số thứ tự trong tool / W1, W2… trên web)."""
        out = []
        for i, a in enumerate(self.tool_state().get("accounts") or []):
            if provider_of(a) == "muse":
                out.append(dict(a, _no=i + 1, _src="tool"))
        with self.lock:
            local = [dict(a) for a in self.local]
        for i, a in enumerate(local):
            out.append(dict(a, _no=f"W{i + 1}", _src="web"))
        return out

    def accounts(self) -> list:
        """Tài khoản Meta Muse dùng được ngay: bật, có cookie, không DIE / tắt, không đang nghỉ (dán cookie mới là dùng lại)."""
        out = []
        for a in self.all_accounts():
            if a.get("enabled") is False or not a.get("cookies"):
                continue
            if str(a.get("status") or "") in ("die", "disabled"):
                continue
            if self._cooling(a):
                continue
            out.append(a)
        return out

    def _find_acc(self, aid: str) -> dict:
        acc = next((a for a in self.all_accounts() if a["id"] == aid), None)
        if acc is None:
            raise ValueError("Không thấy tài khoản này (đã xoá?).")
        return acc

    def account_view(self) -> list:
        """Danh sách cho MCP / web theo dõi — KHÔNG kèm cookie."""
        res = []
        now = time.time()
        day0 = time.mktime(time.localtime(now)[:3] + (0, 0, 0, 0, 0, -1))
        stats: dict = {}
        with self.lock:
            for j in self.jobs.values():
                if j["status"] != "done" or not j.get("accountId"):
                    continue
                s = stats.setdefault(j["accountId"], {"today": 0, "d7": 0, "last": 0})
                t = j.get("finishedAt") or 0
                s["today"] += t >= day0
                s["d7"] += t >= now - 7 * 86400
                s["last"] = max(s["last"], t)
        for a in self.all_accounts():
            cool = self._cooling(a)
            chk = self.checks.get(a["id"]) or {}
            web = a["_src"] == "web"
            status = str(a.get("status") or "") if web else str(chk.get("status") or a.get("status") or "")
            message = (a.get("message") or chk.get("message") or "") if web else (chk.get("message") or "")
            px = a.get("proxy") or {}
            up = a.get("upstream") if web else None
            checked = chk.get("at") or a.get("checkedAt") or 0
            st = stats.get(a["id"]) or {}
            res.append({"id": a["id"], "no": a["_no"], "name": a.get("name"), "source": a["_src"], "toolStatus": a.get("status"),
                        "status": status, "message": message,
                        "enabled": a.get("enabled", True), "busy": a["id"] in self.busy, "checking": bool(chk.get("running")),
                        "checkedAt": checked, "stale": bool(checked) and now - checked > 24 * 3600, "cookies": a.get("cookieCount") if web else None,
                        "cooldown": (time.strftime("%d/%m %H:%M", time.localtime(cool["until"])) + " · " + cool.get("reason", "")) if cool else "",
                        "limitUntil": cool.get("until") or 0, "limitKind": cool.get("kind") or "", "limitReason": cool.get("reason") or "",
                        "limitMsg": cool.get("msg") or "", "limitAt": cool.get("at") or 0, "limitN": cool.get("n"),
                        "note": (self.meta.get(a["id"]) or {}).get("note") or "",
                        "proxy": f"{px.get('host')}:{px.get('port')}" if px.get("host") else "",
                        "proxyUp": (self.bridges.running(int(px.get("port") or 0)) if up else
                                    _bridge_up(px["host"], px["port"]) if px.get("host") in ("127.0.0.1", "localhost") and px.get("port") else None),
                        "proxyPrivate": f"{up['host']}:{up['port']}" if up else "", "proxyExit": (a.get("proxyExit") or {}) if web else {},
                        "proxyErr": self.bridges.errors.get(int(px.get("port") or 0), "") if up else "",
                        "doneToday": st.get("today", 0), "done7d": st.get("d7", 0), "lastDone": st.get("last", 0)})
        return res

    @staticmethod
    def wrap(acc: dict) -> dict:
        """Tài khoản cho engine: hồ sơ Chrome riêng của bộ chạy ("mcp-<id>") — không tranh hồ sơ với tool đang mở."""
        rid = "mcp-" + acc["id"]
        w = dict(acc, id=rid, email=rid, provider="muse")
        w.pop("upstream", None)
        w.pop("proxyExit", None)
        return w

    # ------------------------------------------------------------------ tài khoản dán trên web (máy không cài tool)
    def _load_local(self) -> None:
        try:
            with open(ACCOUNTS_PATH, encoding="utf-8") as fh:
                self.local = [a for a in (json.load(fh).get("accounts") or []) if isinstance(a, dict) and a.get("id")]
        except (OSError, ValueError):
            self.local = []

    def _save_local(self) -> None:
        _atomic_write(ACCOUNTS_PATH, json.dumps({"version": VERSION, "accounts": self.local}, ensure_ascii=False, indent=1))

    def _local(self, aid: str) -> dict:
        a = next((x for x in self.local if x["id"] == aid), None)
        if a is None:
            raise ValueError("Tài khoản này lấy từ Seedance Studio Pro — sửa / xoá trong tool.")
        return a

    def _mark_local(self, aid: str, status: str, message: str) -> None:
        with self.lock:
            a = next((x for x in self.local if x["id"] == aid), None)
            if a is None:
                return
            a.update(status=status, message=message, checkedAt=time.time())
            self._save_local()

    @staticmethod
    def _cookie_note(raw: str) -> str:
        return "" if "hatch_sess" in raw else "Không thấy cookie hatch_sess — có thể chép lúc chưa đăng nhập; bấm Kiểm tra."

    def add_account(self, name: str, cookies: str, note: str = "", proxy: str = "") -> dict:
        cookies = str(cookies or "").strip()
        n = _cookie_count(cookies)
        if not n:
            raise ValueError("Không đọc được cookie muse.ai. Dán đúng cookie xuất từ muse.ai (JSON của tiện ích Cookie-Editor, "
                             "định dạng Netscape, hoặc chuỗi name=value; name=value).")
        sid = _sess_id(cookies)
        if sid:
            dup = next((a for a in self.all_accounts() if _sess_id(a.get("cookies") or "") == sid), None)
            if dup:
                raise ValueError(f"Cookie này là phiên đăng nhập của tài khoản đã có (#{dup['_no']} {dup.get('name')}). "
                                 "Muốn thay cookie cho tài khoản đó thì bấm Thay cookie ở dòng của nó.")
        proxy_raw = str(proxy or "").strip()
        proxy = dict(DEFAULT_PROXY)
        warn = "" if proxy_raw or _bridge_up(proxy["host"], proxy["port"]) else \
            " Cầu nối proxy Mỹ 127.0.0.1:1081 đang TẮT: chạy python tools/muse_proxy.py restart trước khi tạo video."
        with self.lock:
            acc = {"id": "w-" + uuid.uuid4().hex[:8], "name": str(name or "").strip()[:60] or f"Muse {len(self.local) + 1}",
                   "provider": "muse", "cookies": cookies, "cookieCount": n, "enabled": True, "status": "",
                   "message": (self._cookie_note(cookies) + warn).strip(), "addedAt": time.time(), "checkedAt": 0, "proxy": proxy}
            self.local.append(acc)
            self._save_local()
            if str(note or "").strip():
                self.meta.setdefault(acc["id"], {})["note"] = str(note).strip()[:300]
        if note:
            self._save_meta()
        log("thêm tài khoản web", acc["name"], f"({n} cookie, proxy {proxy['host']}:{proxy['port']})")
        pmsg = f"proxy {proxy['host']}:{proxy['port']}"
        if proxy_raw:
            try:
                r = self.set_proxy(acc["id"], proxy_raw)
                pmsg = r["message"]
                warn = (warn + " " + (r.get("warn") or "")).strip()
            except (ValueError, RuntimeError, OSError) as e:
                warn = (warn + f" Proxy riêng CHƯA gắn ({e}); nick tạm dùng cầu nối chung 127.0.0.1:1081.").strip()
        return {"id": acc["id"], "name": acc["name"], "cookies": n, "warn": warn.strip(), "proxyMsg": pmsg}

    def update_account(self, aid: str, b: dict) -> dict:
        if "note" in b:  # ghi chú: cả tài khoản lấy từ tool lẫn tài khoản dán trên web
            self._find_acc(aid)
            with self.lock:
                self.meta.setdefault(aid, {})["note"] = str(b.get("note") or "").strip()[:300]
            self._save_meta()
            if not any(k in b for k in ("name", "enabled", "cookies", "proxy")):
                return {"ok": True}
        res = {"ok": True}
        if "proxy" in b:
            res.update(self.set_proxy(aid, b.get("proxy")))
        with self.lock:
            a = self._local(aid)
            if "name" in b:
                a["name"] = str(b.get("name") or "").strip()[:60] or a["name"]
            if "enabled" in b:
                a["enabled"] = bool(b["enabled"])
            if b.get("cookies"):
                raw = str(b["cookies"]).strip()
                n = _cookie_count(raw)
                if not n:
                    raise ValueError("Không đọc được cookie muse.ai trong nội dung vừa dán.")
                sid = _sess_id(raw)
                dup = next((x for x in self.all_accounts() if x["id"] != aid and sid and _sess_id(x.get("cookies") or "") == sid), None) if sid else None
                if dup:
                    raise ValueError(f"Cookie này là phiên của tài khoản khác (#{dup['_no']} {dup.get('name')}).")
                a.update(cookies=raw, cookieCount=n, status="", message=self._cookie_note(raw), checkedAt=0)
                self.checks.pop(aid, None)
            self._save_local()
        if b.get("cookies"):
            self.clear_cool(aid, kinds=("logout",))  # cookie mới gỡ nghỉ "hết phiên"; hết lượt vẫn giữ tới hạn (cùng nick)
        log("sửa tài khoản web", a["name"], ", ".join(k for k in ("name", "enabled", "cookies", "proxy", "note") if k in b))
        return res

    # ------------------------------------------------------------------ proxy riêng từng nick (cầu nối 127.0.0.1:1082…)
    def _start_bridges(self) -> None:
        """Bật bộ chạy → mở lại cầu nối của mọi nick có proxy riêng (cổng cũ bận thì lấy cổng mới, áp dụng từ lô sau)."""
        changed, taken, n = False, set(), 0
        with self.lock:
            for a in self.local:
                up = a.get("upstream")
                if not up:
                    continue
                port = int((a.get("proxy") or {}).get("port") or 0)
                if not (PORT_FIRST <= port <= PORT_LAST) or port in taken or not port_free(port):
                    port = self.bridges.free_port(taken)
                    a["proxy"] = {"scheme": "socks5", "host": "127.0.0.1", "port": port}
                    changed = True
                try:
                    self.bridges.start(port, up)
                    taken.add(port)
                    n += 1
                except Exception as e:  # noqa: BLE001
                    log("không mở được cầu nối", port, "cho", a.get("name"), e)
            if changed:
                self._save_local()
        if n:
            log("mở", n, "cầu nối proxy riêng")

    def set_proxy(self, aid: str, raw) -> dict:
        """Đổi proxy nick web. raw: "" (bỏ proxy, chạy IP máy) · "chung" (cầu nối 127.0.0.1:1081) · host:port · nguyên dòng
        host:port:user:pass của nhà cung cấp (SOCKS5 có mật khẩu → mở cầu nối riêng 127.0.0.1:1082…, kiểm IP thoát rồi mới lưu)."""
        from backend.proxycheck import check as proxy_check
        with self.lock:
            a0 = self._local(aid)
            name = a0.get("name")
            old_port = int((a0.get("proxy") or {}).get("port") or 0) if a0.get("upstream") else 0
            taken = {int((x.get("proxy") or {}).get("port") or 0) for x in self.local if x.get("upstream") and x["id"] != aid}
            others = {(x["upstream"]["host"], int(x["upstream"]["port"])): x.get("name") for x in self.local if x.get("upstream") and x["id"] != aid}
        if aid in self.busy:
            raise ValueError("Nick đang chạy lô, chờ lô xong rồi đổi proxy.")
        upstream, exit_info, warn = None, None, ""
        if isinstance(raw, dict):  # API cũ: {scheme, host, port, user, pass}
            if not (raw.get("host") and str(raw.get("port") or "").isdigit()):
                raise ValueError("Proxy thiếu host / port.")
            raw = (f"{raw.get('scheme') or 'socks5'}://" + (f"{raw['user']}:{raw.get('pass') or ''}@" if raw.get("user") else "")
                   + f"{raw['host']}:{raw['port']}")
        text = str(raw or "").strip()
        if text.lower() in ("chung", "shared", "1081", "127.0.0.1:1081"):
            new = dict(DEFAULT_PROXY)
            label = "cầu nối chung 127.0.0.1:1081"
            if not _bridge_up(new["host"], new["port"]):
                warn = "Cầu nối chung 127.0.0.1:1081 đang TẮT: chạy python tools/muse_proxy.py restart."
        elif not text:
            new, label = None, "không proxy (IP máy này)"
            warn = "Không proxy: Muse thấy IP Việt Nam và thường chặn tạo video."
        else:
            px = parse_line(text)
            if px["user"] and px["scheme"] == "socks5":
                port = self.bridges.free_port(taken | ({old_port} if old_port else set()))
                self.bridges.start(port, px)
                r = proxy_check({"scheme": "socks5", "host": "127.0.0.1", "port": port})
                if not r.get("alive"):
                    err = self.bridges.errors.get(port) or r.get("error") or "không kết nối được"
                    self.bridges.stop(port)
                    raise ValueError(f"Proxy {px['host']}:{px['port']} không dùng được ({err}). Chưa đổi gì.")
                new = {"scheme": "socks5", "host": "127.0.0.1", "port": port}
                upstream = px
                exit_info = {"ip": r.get("ip") or "", "country": r.get("country") or "", "ms": r.get("ms") or 0, "at": time.time()}
                label = f"proxy riêng {px['host']}:{px['port']} → IP {exit_info['ip']} {exit_info['country']} (cầu nối 127.0.0.1:{port})"
                if exit_info["country"] and exit_info["country"] != "US":
                    warn = f"IP ra {exit_info['country']}, không phải Mỹ: Muse có thể chặn tạo video."
                dup = others.get((px["host"], int(px["port"])))
                if dup:
                    warn = (warn + f" Cùng cổng với nick {dup} (chung IP).").strip()
            else:
                new = {k: v for k, v in px.items() if v}
                if new.get("host") not in ("127.0.0.1", "localhost"):
                    r = proxy_check(dict(new))
                    if not r.get("alive"):
                        raise ValueError(f"Proxy {px['host']}:{px['port']} không dùng được ({r.get('error') or 'không kết nối được'}). Chưa đổi gì.")
                    exit_info = {"ip": r.get("ip") or "", "country": r.get("country") or "", "ms": r.get("ms") or 0, "at": time.time()}
                    if exit_info["country"] and exit_info["country"] != "US":
                        warn = f"IP ra {exit_info['country']}, không phải Mỹ: Muse có thể chặn tạo video."
                label = f"proxy {px['host']}:{px['port']}" + (f" → IP {exit_info['ip']} {exit_info['country']}" if exit_info else "")
        with self.lock:
            a = self._local(aid)
            if new:
                a["proxy"] = new
            else:
                a.pop("proxy", None)
            for k, v in (("upstream", upstream), ("proxyExit", exit_info)):
                if v:
                    a[k] = v
                else:
                    a.pop(k, None)
            self._save_local()
        if old_port and old_port != (new or {}).get("port"):
            self.bridges.stop(old_port)
        log("đổi proxy", name, "→", label)  # không ghi user / mật khẩu
        return {"ok": True, "message": f"{name}: {label}. Áp dụng từ lô sau.", "warn": warn}

    def proxy_bulk(self, text: str, overwrite: bool = False) -> dict:
        """Dán cả danh sách proxy → chia mỗi nick web một dòng (bỏ dòng đã có nick dùng; dòng hỏng thì thử dòng kế)."""
        lines, out = [], []
        for ln in str(text or "").splitlines():
            ln = ln.strip()
            if not ln or ln.startswith("#"):
                continue
            try:
                px = parse_line(ln)
            except ValueError as e:
                out.append({"name": "", "ok": False, "message": f"Bỏ dòng sai dạng ({e})"})
                continue
            lines.append((ln, (px["host"], px["port"])))
        with self.lock:
            used = {(x["upstream"]["host"], int(x["upstream"]["port"])) for x in self.local if x.get("upstream")}
            targets = [x["id"] for x in self.local if overwrite or not x.get("upstream")]
        queue = [ln for ln in lines if ln[1] not in used]
        for aid in targets:
            acc = next((x for x in self.local if x["id"] == aid), None)
            if acc is None:
                continue
            if aid in self.busy:
                out.append({"name": acc.get("name"), "ok": False, "message": "đang chạy lô, bỏ qua"})
                continue
            done = False
            while queue and not done:
                ln, key = queue.pop(0)
                try:
                    r = self.set_proxy(aid, ln)
                    out.append({"name": acc.get("name"), "ok": True, "message": r["message"], "warn": r.get("warn") or ""})
                    done = True
                except (ValueError, RuntimeError, OSError) as e:
                    out.append({"name": acc.get("name"), "ok": False, "message": f"{key[0]}:{key[1]} hỏng ({e}), thử dòng kế"})
            if not done and not queue:
                out.append({"name": acc.get("name"), "ok": False, "message": "hết dòng proxy dùng được"})
        return {"ok": True, "results": out, "left": len(queue)}

    def delete_account(self, aid: str) -> dict:
        with self.lock:
            a = self._local(aid)
            if aid in self.busy:
                raise ValueError("Tài khoản đang chạy lô — chờ lô xong rồi xoá.")
            self.local.remove(a)
            self._save_local()
            self.checks.pop(aid, None)
        if a.get("upstream"):
            self.bridges.stop(int((a.get("proxy") or {}).get("port") or 0))
        log("xoá tài khoản web", a.get("name"))
        return {"ok": True}

    def check_account(self, aid: str) -> dict:
        """Kiểm phiên muse.ai ở luồng nền (mở Chrome ẩn của hồ sơ tài khoản ~10–40 giây) — web theo dõi đọc kết quả qua /accounts."""
        acc = self._find_acc(aid)
        if aid in self.busy:
            return {"ok": False, "message": "Tài khoản đang chạy lô — đang dùng được, không cần kiểm."}
        with self.lock:
            if (self.checks.get(aid) or {}).get("running"):
                return {"ok": True, "message": "Đang kiểm…"}
            self.checks[aid] = {"running": True, "at": time.time(), "status": "", "message": "Đang kiểm phiên muse.ai…"}

        def run():
            try:
                r = self.engine.check_account(self.wrap(acc)) or {}
                st, msg = str(r.get("status") or ""), str(r.get("message") or "")
            except Exception as e:  # noqa: BLE001
                st, msg = "error", str(e)[:300]
            with self.lock:
                self.checks[aid] = {"running": False, "at": time.time(), "status": st,
                                    "message": msg or ("Còn đăng nhập — dùng được." if st == "ready" else "")}
            if st == "ready":
                self.clear_cool(aid, kinds=("logout",))  # còn đăng nhập không có nghĩa còn lượt: giữ mốc hết lượt
            if acc["_src"] == "web" and st in ("ready", "die"):
                self._mark_local(aid, st, "" if st == "ready" else msg)
            log("kiểm phiên", acc.get("name"), "→", st, msg[:120])

        threading.Thread(target=run, name="check-" + aid, daemon=True).start()
        return {"ok": True, "message": "Đang kiểm phiên muse.ai…"}

    def open_browser(self, aid: str) -> dict:
        """Mở cửa sổ Chrome THẬT của hồ sơ tài khoản (cùng hồ sơ bộ chạy dùng) — xem / đăng nhập tay; đóng cửa sổ là trả lại cho lô."""
        acc = self._find_acc(aid)
        if aid in self.busy:
            return {"ok": False, "message": "Tài khoản đang chạy lô — dùng nút Xem trực tiếp."}
        return self.engine.open_browser(self.wrap(acc))

    def live(self, aid: str) -> dict:
        """Ảnh chụp tab Chrome đang chạy lô của tài khoản (engine chụp thêm ~25 giây sau mỗi lần hỏi)."""
        try:
            return self.engine.peek(self.wrap(self._find_acc(aid)))
        except ValueError:
            raise
        except Exception as e:  # noqa: BLE001
            return {"running": False, "message": str(e)[:200]}

    # ------------------------------------------------------------------ tạo việc
    def add_jobs(self, specs: list) -> list:
        ids = []
        now = time.time()
        with self.lock:
            for k, s in enumerate(specs):
                prompt = str(s.get("prompt") or "").strip()
                if not prompt:
                    continue
                imgs = [p for p in (s.get("images") or []) if p]
                for p in imgs:
                    if not (str(p).startswith("data:") or os.path.isfile(p)):
                        raise ValueError(f"Không thấy ảnh tham chiếu: {p}")
                names = list(s.get("image_names") or [])
                names = [str(names[i]) if i < len(names) and names[i] else "@" + re.sub(r"^\d+[_\-. ]+", "", os.path.splitext(os.path.basename(str(p)))[0])
                         if not str(p).startswith("data:") else "" for i, p in enumerate(imgs)]
                notes = list(s.get("image_notes") or [])
                project = media.safe_name(str(s.get("project") or "MCP"), 60) or "MCP"
                jid = "j-" + uuid.uuid4().hex[:12]
                self.jobs[jid] = {
                    "id": jid, "status": "queued", "stage": "Chờ tới lượt", "progress": 0, "error": "",
                    "prompt": prompt, "duration": int(s.get("duration") or 10), "ratio": str(s.get("ratio") or "9:16"),
                    "refs": {"images": imgs, "names": names, "notes": [str(notes[i]) if i < len(notes) else "" for i in range(len(imgs))]} if imgs else None,
                    "project": project, "refSet": s.get("ref_set") or "", "refRoot": s.get("ref_root") or "", "refOrder": s.get("ref_order", 0),
                    "runId": str(s.get("run_id") or ""), "outDir": os.path.normpath(s["out_dir"]) if s.get("out_dir") else "",
                    "priority": int(s.get("priority") or 0), "createdAt": now + k * 1e-3, "startedAt": 0, "finishedAt": 0,
                    "accountId": s.get("account_id") or "", "prefAccountId": s.get("account_id") or "", "conv": "", "convAccountId": "",
                    "attempts": 0, "toolfailRounds": 0, "holdUntil": 0, "result": None, "mergeVariants": bool(s.get("merge_variants", True)),
                    "followConv": str(s.get("follow_conv") or ""),  # 04/12: gửi vào thread Muse có sẵn (clip nối tiếp cùng giọng)
                }
                ids.append(jid)
            self.touch()
        self.save()
        log("thêm", len(ids), "việc")
        return ids

    def add_folder(self, folder: str, project: str = "", duration: int = 10, ratio: str = "9:16", priority: int = 0, merge_variants: bool = True,
                   out_dir: str = "") -> dict:
        sets = refsets.scan(folder)
        if not sets:
            raise ValueError("Thư mục không có thư mục con nào có prompts.txt (hoặc prompts.index.txt).")
        root = os.path.normpath(folder)
        if not project:  # …\creatives\<đợt>\upload → tên đợt
            parts = [p for p in re.split(r"[\\/]", root) if p]
            project = parts[-2] if parts and parts[-1].lower() == "upload" and len(parts) > 1 else parts[-1]
        run = "r-" + uuid.uuid4().hex[:8]  # mỗi lần gửi thư mục một đợt → chạy lại cùng thư mục không ghép lẫn cảnh của lần trước
        specs = []
        for si, x in enumerate(sets):
            for p in x["prompts"]:
                specs.append({"prompt": p, "images": x["images"][:9], "image_names": x["names"][:9], "image_notes": (x.get("notes") or [])[:9],
                              "duration": duration, "ratio": ratio, "project": project, "ref_set": x["name"], "ref_root": root, "ref_order": si,
                              "priority": priority, "merge_variants": merge_variants, "run_id": run, "out_dir": out_dir})
        ids = self.add_jobs(specs)
        name = media.safe_name(project, 60)
        return {"project": name, "runId": run, "folders": len(sets), "jobs": ids,
                "outDir": os.path.normpath(out_dir) if out_dir else self.out_dir(name)}

    def out_dir(self, project: str) -> str:
        st = self.tool_state()
        base = ((st.get("settings") or {}).get("videoDir") or "").strip()
        drive = os.path.splitdrive(base)[0]
        if not base or (drive and not os.path.isdir(drive + "\\")):
            base = default_video_dir()
        return os.path.join(base, media.safe_name(project, 60) or "MCP")

    def job_dir(self, j: dict) -> str:
        return j.get("outDir") or self.out_dir(j["project"])

    # ------------------------------------------------------------------ chạy
    def loop(self) -> None:
        log("bộ chạy bắt đầu · engine", getattr(self.engine, "label", "?"), "· ffmpeg", bool(self.ffmpeg))
        if not self.muse_ok:
            log("KHÔNG chạy được: engine Meta Muse chưa nạp (thiếu playwright?) — cài: pip install playwright && python -m playwright install chromium")
        last_save = 0.0
        while True:
            try:
                if self.muse_ok:
                    self.schedule()
                    self.auto_check()
                self.merge_ready()
            except Exception:  # noqa: BLE001
                log("lỗi vòng lặp:", traceback.format_exc()[-600:])
            if time.time() - last_save > 2:
                try:
                    self.save()
                except OSError as e:
                    log("không lưu được jobs.json:", e)
                last_save = time.time()
            time.sleep(2)

    def auto_check(self) -> None:
        """Tự kiểm phiên muse.ai của tài khoản đang rảnh khi lần kiểm cuối quá 12 giờ (mỗi 10 phút tối đa 1 tài khoản).
        Bỏ qua: đang chạy lô / đang kiểm / tắt / DIE (chờ dán cookie mới) / đang nghỉ hết phiên / còn việc chờ (lô sắp lấy)."""
        now = time.time()
        if now - self._last_autocheck < AUTO_CHECK_SCAN:
            return
        self._last_autocheck = now
        with self.lock:
            if any(j["status"] == "queued" and (j.get("holdUntil") or 0) <= now for j in self.jobs.values()):
                return
            if any((c or {}).get("running") for c in self.checks.values()):
                return
        for a in self.all_accounts():
            if a.get("enabled") is False or not a.get("cookies") or a["id"] in self.busy:
                continue
            if str(a.get("status") or "") in ("die", "disabled") or (self._cooling(a).get("kind") == "logout"):
                continue
            last = (self.checks.get(a["id"]) or {}).get("at") or a.get("checkedAt") or 0
            if now - last < AUTO_CHECK_EVERY:
                continue
            log("tự kiểm phiên", a.get("name"), "(lần cuối", time.strftime("%d/%m %H:%M", time.localtime(last)) if last else "chưa kiểm", ")")
            self.check_account(a["id"])
            return

    def schedule(self) -> None:
        now = time.time()
        with self.lock:
            queued = [j for j in self.jobs.values() if j["status"] == "queued" and (j.get("holdUntil") or 0) <= now]
        if not queued:
            return
        accs = self.accounts()
        # đang kiểm phiên = hồ sơ Chrome đang mở → không giao lô cùng lúc (hai tiến trình tranh một hồ sơ)
        free = [a for a in accs if a["id"] not in self.busy and not (self.checks.get(a["id"]) or {}).get("running")]
        if not free:
            return
        queued.sort(key=lambda j: (-j.get("priority", 0), j.get("createdAt", 0)))
        # việc có thread cũ / chỉ định tài khoản → đúng tài khoản đó; còn lại chia đều cho các tài khoản rảnh
        ids_ok = {a["id"] for a in accs}
        loose = [j for j in queued if not (j.get("prefAccountId") in ids_ok)]
        share = max(1, math.ceil(len(loose) / max(1, len(free))))
        for a in free:
            mine = [j for j in queued if j.get("prefAccountId") == a["id"]]
            take = mine[:BATCH_MAX]
            room = min(BATCH_MAX, share) - len(take)
            while room > 0 and loose:
                take.append(loose.pop(0))
                room -= 1
            if take:
                self.start_batch(a, take)

    def start_batch(self, acc: dict, jobs: list) -> None:
        bid = "b-" + uuid.uuid4().hex[:8]
        wrapped = self.wrap(acc)
        tasks = []
        with self.lock:
            self.busy[acc["id"]] = bid
            for j in jobs:
                j.update(status="running", stage="Chờ lượt trong lô", progress=2, accountId=acc["id"], startedAt=j.get("startedAt") or time.time(), error="")
                j["attempts"] = j.get("attempts", 0) + 1
                self.cancels[j["id"]] = threading.Event()
                t = {"id": j["id"], "kind": "video", "prompt": j["prompt"], "duration": j["duration"], "ratio": j["ratio"], "source": "muse",
                     "model": "meta_muse", "mode": "image" if j.get("refs") else "text", "refs": j.get("refs"), "refSet": j.get("refSet") or "",
                     "outDir": self.job_dir(j)}
                if j.get("conv") and j.get("convAccountId") == acc["id"]:  # tạo lại / dò lại trong thread cũ
                    t["retryConv"] = {"conv": j["conv"], "accountId": wrapped["id"]}
                elif j.get("followConv"):
                    t["followConv"] = j["followConv"]
                tasks.append(t)
            self.touch()
        log(f"lô {bid}: {len(tasks)} video trên #{acc.get('_no')} {acc.get('name')}")
        threading.Thread(target=self.run_batch, args=(bid, acc, wrapped, tasks), name="batch-" + bid, daemon=True).start()

    def run_batch(self, bid: str, acc: dict, wrapped: dict, tasks: list) -> None:
        resolved: set = set()
        settings = {"videoDir": os.path.dirname(tasks[0]["outDir"]) if tasks else default_video_dir(), "maxWaitMin": 20, "pollMs": 3000, "ffmpeg": self.ffmpeg}

        def progress(tid, p, stage=None, meta=None):
            with self.lock:
                j = self.jobs.get(tid)
                if not j or j["status"] != "running" or tid in resolved:
                    return
                if p is not None:
                    j["progress"] = round(float(p))
                if stage:
                    j["stage"] = stage
                if meta and meta.get("conv"):
                    j["conv"], j["convAccountId"] = meta["conv"], acc["id"]
                self.touch()

        def done(tid, result):
            if tid in resolved:
                return
            resolved.add(tid)
            with self.lock:
                j = self.jobs.get(tid)
                if not j:
                    return
                r = dict(result or {})
                thumb = _file_of(str(r.pop("thumb", "") or ""))  # ảnh thu nhỏ engine lưu thành tệp → web theo dõi hiện ngay
                if thumb:
                    r["thumbFile"] = thumb
                j.update(status="done", progress=100, stage="", result=r, finishedAt=time.time(), holdUntil=0, error="")
                if r.get("conv"):
                    j["conv"], j["convAccountId"] = r["conv"], acc["id"]
                self.touch()
            log("xong", tid, (j.get("refSet") or j["prompt"][:40]), "→", r.get("file"))

        def error(tid, msg, kind=None, meta=None):
            if tid in resolved:
                return
            resolved.add(tid)
            with self.lock:
                j = self.jobs.get(tid)
                if not j:
                    return
                if meta and meta.get("conv"):
                    j["conv"], j["convAccountId"] = meta["conv"], acc["id"]
                self._on_error(j, acc, str(msg or "Lỗi không rõ"), kind)
                self.touch()

        try:
            self.engine.submit_batch(tasks, wrapped, settings, progress, done, error, {t["id"]: self.cancels[t["id"]] for t in tasks})
        except Exception as e:  # noqa: BLE001
            kind = getattr(e, "kind", None) or ("quota" if type(e).__name__ == "QuotaExceeded" else "logout" if type(e).__name__ == "LoggedOut" else None)
            log(f"lô {bid} lỗi:", type(e).__name__, str(e)[:300])
            for t in tasks:
                error(t["id"], str(e) or type(e).__name__, kind)
        finally:
            with self.lock:
                for t in tasks:  # engine kết thúc mà chưa trả lời việc nào → xếp lại (dò thread cũ nếu có)
                    if t["id"] not in resolved:
                        j = self.jobs.get(t["id"])
                        if j and j["status"] == "running":
                            self._requeue(j, acc, 30, "Lô kết thúc mà chưa có video — dò lại thread / gửi lại")
                    self.cancels.pop(t["id"], None)
                self.busy.pop(acc["id"], None)
                self.touch()
            log(f"lô {bid} kết thúc")

    def _requeue(self, j: dict, acc: dict, delay: float, stage: str) -> None:
        j.update(status="queued", stage=stage, progress=0, holdUntil=time.time() + delay)
        j["prefAccountId"] = j.get("convAccountId") if j.get("conv") else ""

    def _on_error(self, j: dict, acc: dict, msg: str, kind) -> None:
        if j["status"] == "cancelled":
            return
        if kind == "quota":
            prev = self.cool.get(acc["id"]) or {}
            now = time.time()
            if not (prev.get("kind") in ("quota", "manual") and (prev.get("until") or 0) > now):  # cả lô cùng báo → chỉ ghi lần đầu
                until, label = limit_until(msg, now)
                last_end = max((self.meta.get(acc["id"]) or {}).get("lastLimitEnd") or 0, now - 7 * 86400)
                n = self._done_since(acc["id"], last_end)
                with self.lock:
                    self.meta.setdefault(acc["id"], {})["lastLimitEnd"] = until
                self.set_cool(acc["id"], until, label, "quota", msg=msg, cookies=acc.get("cookies"), n=n)
                log(f"#{acc.get('_no')} hết lượt ({label}, {n} video từ lần mở trước) → nghỉ tới {time.strftime('%d/%m %H:%M', time.localtime(until))} · Muse: {msg[:200]}")
            j.update(status="queued", stage="Tài khoản hết lượt — chuyển tài khoản khác", progress=0, holdUntil=0, prefAccountId="", conv="", convAccountId="")
            return
        if kind == "logout":
            self.set_cool(acc["id"], time.time() + ACCOUNT_COOLDOWN, "cookie hết hạn, dán cookie mới", "logout", msg=msg, cookies=acc.get("cookies"))
            self._mark_local(acc["id"], "die", "Cookie hết hạn (muse.ai đã đăng xuất) — dán cookie mới cho tài khoản này.")
            log(f"#{acc.get('_no')} đăng xuất (cookie hết hạn) → bỏ qua tới khi dán cookie mới")
            j.update(status="queued", stage="Tài khoản hết phiên — chuyển tài khoản khác", progress=0, holdUntil=0, prefAccountId="", conv="", convAccountId="")
            return
        if kind != "refusal" and SOFT_REFUSAL_RE.search(msg) and not re.search(r"\b50[234]\b|upstream", msg, re.I):
            kind, msg = "refusal", "Muse từ chối nội dung (nhắn lại vẫn từ chối): " + msg
        if kind == "refusal":
            j.update(status="failed", error=msg, finishedAt=time.time())
            log("từ chối nội dung:", j["id"], msg[:160])
            return
        if kind == "toolfail" and j.get("conv") and j.get("toolfailRounds", 0) < TOOLFAIL_ROUNDS:
            j["toolfailRounds"] = j.get("toolfailRounds", 0) + 1
            self._requeue(j, acc, TOOLFAIL_DELAY, f"Muse lỗi máy chủ — tự tạo lại trong thread cũ lúc {time.strftime('%H:%M', time.localtime(time.time() + TOOLFAIL_DELAY))} (vòng {j['toolfailRounds']}/{TOOLFAIL_ROUNDS})")
            return
        if kind in ("recheck", "requeue"):
            self._requeue(j, acc, 60 if kind == "recheck" else 5, "Dò lại thread đã gửi" if kind == "recheck" else "Xếp lại")
            if kind == "requeue":
                j["attempts"] = max(0, j.get("attempts", 1) - 1)
            return
        if j.get("attempts", 0) < MAX_ATTEMPTS and kind != "input":
            self._requeue(j, acc, RETRY_DELAY if j.get("conv") else 10, f"Lỗi — thử lại ({j.get('attempts', 0)}/{MAX_ATTEMPTS}): {msg[:120]}")
            return
        j.update(status="failed", error=msg, finishedAt=time.time())
        log("lỗi:", j["id"], msg[:200])

    # ------------------------------------------------------------------ ghép mẫu v<k>
    def merge_ready(self) -> None:
        if not self.ffmpeg:
            return
        with self.lock:
            groups: dict = {}
            for j in self.jobs.values():
                m = VARIANT_RE.search(j.get("refSet") or "")
                if not m or not j.get("mergeVariants", True) or j["status"] == "cancelled":
                    continue
                run = j.get("runId") or ""  # việc cũ (chưa có đợt) giữ khoá cũ → không ghép lại
                key = f"{j['project']}|{j.get('refRoot') or ''}|" + (run + "|" if run else "") + f"v{int(m.group(1))}"
                groups.setdefault(key, []).append((int(m.group(2)), j))
            todo = []
            for key, lst in groups.items():
                # mỗi cảnh c<j> lấy bản XONG mới nhất (cảnh chạy lại bằng câu lệnh sửa thì bản lỗi cũ không chặn ghép);
                # cảnh chưa có bản xong mà còn bản đang chờ / chạy → chờ; chỉ toàn bản lỗi → chưa ghép mẫu này
                by_c: dict = {}
                for c, j in lst:
                    by_c.setdefault(c, []).append(j)
                pick, wait = [], False
                for c, js in by_c.items():
                    ok = [j for j in js if j["status"] == "done" and (j.get("result") or {}).get("path")]
                    if ok:
                        pick.append((c, max(ok, key=lambda j: j.get("finishedAt") or 0)))
                    else:
                        wait = True
                if key in self.merging or wait or len(pick) < 2:
                    continue
                lst = sorted(pick, key=lambda x: x[0])
                paths = [j["result"]["path"] for _, j in lst]
                sig = "|".join(paths)
                if (self.merges.get(key) or {}).get("sig") == sig:
                    continue
                if not all(os.path.isfile(p) for p in paths):
                    continue
                self.merging.add(key)
                todo.append((key, lst, paths, sig))
        for key, lst, paths, sig in todo:
            threading.Thread(target=self._merge, args=(key, lst, paths, sig), name="merge", daemon=True).start()

    def _merge(self, key: str, lst: list, paths: list, sig: str) -> None:
        j0 = lst[0][1]
        m = VARIANT_RE.search(j0.get("refSet") or "")
        slug = re.sub(r"^S?\d+_v\d+c\d+[-_]?", "", j0.get("refSet") or "", flags=re.I).replace("-", " ").strip() or f"mẫu v{m.group(1)}"
        name = media.safe_name(f"{slug} (mẫu v{int(m.group(1))} · {len(paths)} cảnh)", 80)
        out = os.path.join(self.job_dir(j0), f"{name}-TONG-{time.strftime('%Y%m%d-%H%M%S')}.mp4")
        try:
            log("ghép", key, "·", len(paths), "cảnh →", os.path.basename(out))
            media.concat(paths, out, self.ffmpeg)
            with self.lock:
                self.merges[key] = {"sig": sig, "path": out, "at": time.time(), "parts": len(paths)}
                self.touch()
            log("ghép xong:", out)
        except Exception as e:  # noqa: BLE001
            with self.lock:
                self.merges[key] = {"sig": sig, "error": str(e)[:300], "at": time.time()}
                self.touch()
            log("ghép lỗi:", key, str(e)[:300])
        finally:
            with self.lock:
                self.merging.discard(key)

    # ------------------------------------------------------------------ điều khiển
    def cancel(self, ids=None, project=None) -> int:
        n = 0
        with self.lock:
            for j in self.jobs.values():
                if (ids and j["id"] in ids) or (project and j["project"] == media.safe_name(project, 60)):
                    if j["status"] in ("queued", "running"):
                        ev = self.cancels.get(j["id"])
                        if ev:
                            ev.set()
                        j.update(status="cancelled", stage="", finishedAt=time.time())
                        n += 1
            self.touch()
        return n

    def retry(self, ids) -> int:
        n = 0
        with self.lock:
            for j in self.jobs.values():
                if j["id"] in (ids or []) and j["status"] in ("failed", "cancelled"):
                    j.update(status="queued", stage="Tạo lại" + (" trong thread cũ" if j.get("conv") else ""), progress=0, error="", holdUntil=0,
                             attempts=0, toolfailRounds=0, prefAccountId=j.get("convAccountId") if j.get("conv") else "")
                    n += 1
            self.touch()
        return n

    def view(self, j: dict) -> dict:
        r = j.get("result") or {}
        path = r.get("path") or ""
        return {"id": j["id"], "status": j["status"], "stage": j.get("stage") or "", "progress": j.get("progress", 0), "project": j["project"], "run": j.get("runId") or "",
                "folder": j.get("refSet") or "", "prompt": j["prompt"][:160], "account": j.get("accountId") or "", "thread": j.get("conv") or "",
                "file": path, "duration": r.get("duration"), "error": j.get("error") or "",
                "createdAt": time.strftime("%d/%m %H:%M", time.localtime(j.get("createdAt") or 0)),
                "finishedAt": time.strftime("%d/%m %H:%M", time.localtime(j["finishedAt"])) if j.get("finishedAt") else "",
                "ratio": j.get("ratio") or "", "want": j.get("duration"), "attempts": j.get("attempts", 0), "sizeMb": r.get("sizeMb"),
                "images": len((j.get("refs") or {}).get("images") or []), "hasFile": bool(path) and os.path.isfile(path),
                "t0": j.get("createdAt") or 0, "ts": j.get("startedAt") or 0, "t1": j.get("finishedAt") or 0}

    def list_jobs(self, ids=None, project=None, status=None, limit=200, rev=None) -> dict:
        if rev is not None and rev == self.rev:
            return {"rev": self.rev, "same": True}
        with self.lock:
            rev_now = self.rev
            js = [j for j in self.jobs.values() if (not ids or j["id"] in ids) and (not project or j["project"] == media.safe_name(project, 60))
                  and (not status or j["status"] == status)]
            js.sort(key=lambda j: j.get("createdAt", 0))
            counts: dict = {}
            for j in js:
                counts[j["status"]] = counts.get(j["status"], 0) + 1
            merged = [{"key": k, "mid": _mid(k), "project": k.split("|")[0], "variant": k.split("|")[-1], **v,
                       "exists": bool(v.get("path")) and os.path.isfile(v["path"])}
                      for k, v in self.merges.items() if not project or k.startswith(media.safe_name(project, 60) + "|")]
            for m in merged:
                m.pop("sig", None)
                m.pop("thumbFile", None)
        return {"rev": rev_now, "counts": counts, "jobs": [self.view(j) for j in js[-limit:]], "merged": merged}

    def job_detail(self, jid: str) -> dict:
        with self.lock:
            j = self.jobs.get(jid)
            if not j:
                raise ValueError("Không thấy việc này.")
            d = self.view(j)
            refs = j.get("refs") or {}
            d.update(prompt=j["prompt"], refNames=refs.get("names") or [], outDir=self.job_dir(j),
                     refImages=[os.path.basename(p) for p in refs.get("images") or [] if not str(p).startswith("data:")])
        return d

    def video_path(self, jid: str = "", mid: str = "") -> str:
        with self.lock:
            if jid:
                return ((self.jobs.get(jid) or {}).get("result") or {}).get("path") or ""
            return next((v.get("path") or "" for k, v in self.merges.items() if _mid(k) == mid), "")

    def thumb_path(self, jid: str = "", mid: str = "") -> str:
        """Ảnh thu nhỏ của video: tệp engine đã lưu, chưa có (việc cũ / video tổng) thì cắt bằng ffmpeg một lần rồi nhớ lại."""
        with self.lock:
            if jid:
                rec = (self.jobs.get(jid) or {}).get("result") or {}
                ratio = (self.jobs.get(jid) or {}).get("ratio") or "9:16"
            else:
                rec = next((v for k, v in self.merges.items() if _mid(k) == mid), {})
                ratio = "9:16"
            tf, path = rec.get("thumbFile") or "", rec.get("path") or ""
        if tf and os.path.isfile(tf):
            return tf
        if not (self.ffmpeg and path and os.path.isfile(path)):
            return ""
        tf = _file_of(media.video_thumb(self.ffmpeg, path, ratio, path))
        if tf:
            with self.lock:
                rec["thumbFile"] = tf
                self._dirty = True  # không tăng rev: ảnh thu nhỏ không làm web vẽ lại danh sách
        return tf

    def reveal(self, b: dict) -> dict:
        """Mở thư mục của việc / video tổng / dự án — chỉ đường dẫn bộ chạy đã ghi, không nhận đường dẫn tự do."""
        if b.get("job") or b.get("merged"):
            p = self.video_path(str(b.get("job") or ""), str(b.get("merged") or ""))
            if not p or not os.path.isfile(p):
                raise ValueError("Tệp video không còn ở chỗ cũ (đã xoá / chuyển đi).")
            _reveal(p, True)
            return {"ok": True}
        if b.get("project"):
            with self.lock:
                j = next((x for x in sorted(self.jobs.values(), key=lambda x: -(x.get("createdAt") or 0)) if x["project"] == b["project"]), None)
            if j is None:
                raise ValueError("Không thấy dự án này.")
            d = self.job_dir(j)
            if not os.path.isdir(d):
                raise ValueError("Thư mục dự án chưa có (chưa có video nào xong).")
            _reveal(d, False)
            return {"ok": True}
        raise ValueError("Thiếu job / merged / project.")

    def health(self) -> dict:
        with self.lock:
            counts: dict = {}
            for j in self.jobs.values():
                counts[j["status"]] = counts.get(j["status"], 0) + 1
            return {"ok": True, "version": VERSION, "pid": os.getpid(), "counts": counts, "busyAccounts": list(self.busy), "ffmpeg": bool(self.ffmpeg),
                    "engine": getattr(self.engine, "label", "?"), "museOk": self.muse_ok, "usableAccounts": len(self.accounts()),
                    "dashboard": f"http://{HOST}:{PORT}/", "log": LOG_PATH, "jobsFile": JOBS_PATH}


# ---------------------------------------------------------------------- HTTP
RUNNER: Runner | None = None


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):  # noqa: D401 — im lặng
        pass

    def _send(self, code: int, obj) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n).decode("utf-8") or "{}") if n else {}

    def _local(self) -> bool:
        """Chỉ phục vụ chính máy này: Host / Origin phải là 127.0.0.1 / localhost (chặn trang web lạ và DNS rebinding)."""
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]").lower()
        origin = self.headers.get("Origin") or ""
        if host not in LOCAL_HOSTS:
            return False
        return not origin or (urllib.parse.urlparse(origin).hostname or "").lower() in LOCAL_HOSTS

    def _send_file(self, path: str, ctype: str, download: bool = False) -> None:
        """Gửi tệp, có hỗ trợ Range (thẻ <video> tua được)."""
        size = os.path.getsize(path)
        start, end = 0, size - 1
        m = re.match(r"bytes=(\d*)-(\d*)$", (self.headers.get("Range") or "").strip())
        if m and (m.group(1) or m.group(2)):
            if m.group(1):
                start = int(m.group(1))
                end = min(int(m.group(2)), size - 1) if m.group(2) else size - 1
            else:
                start = max(0, size - int(m.group(2)))
            if start > end or start >= size:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        else:
            self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Cache-Control", "no-cache")
        if download:
            self.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + urllib.parse.quote(os.path.basename(path)))
        self.end_headers()
        with open(path, "rb") as fh:
            fh.seek(start)
            left = end - start + 1
            while left > 0:
                chunk = fh.read(min(1 << 20, left))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    return
                left -= len(chunk)

    @staticmethod
    def _tail(path: str, n: int) -> list:
        try:
            with open(path, "rb") as fh:
                fh.seek(0, os.SEEK_END)
                fh.seek(max(0, fh.tell() - 400_000))
                lines = fh.read().decode("utf-8", "replace").splitlines()
        except OSError:
            return []
        return lines[-n:]

    def do_GET(self):  # noqa: N802
        if not self._local():
            return self._send(403, {"error": "chỉ mở được trên chính máy chạy bộ chạy (127.0.0.1)"})
        u = urllib.parse.urlparse(self.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        try:
            if u.path in ("/", "/dashboard"):
                with open(DASH_FILE, "rb") as fh:
                    body = fh.read()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)
                return None
            if u.path == "/health":
                return self._send(200, RUNNER.health())
            if u.path == "/accounts":
                return self._send(200, {"accounts": RUNNER.account_view()})
            if u.path == "/jobs":
                ids = [x for x in (q.get("ids") or "").split(",") if x]
                rev = int(q["rev"]) if (q.get("rev") or "").isdigit() else None
                return self._send(200, RUNNER.list_jobs(ids or None, q.get("project"), q.get("status"), int(q.get("limit") or 200), rev))
            if u.path == "/job":
                return self._send(200, RUNNER.job_detail(q.get("id") or ""))
            if u.path == "/video":
                p = RUNNER.video_path(q.get("id") or "", q.get("mid") or "")
                if not p or not os.path.isfile(p):
                    return self._send(404, {"error": "không thấy tệp video"})
                return self._send_file(p, "video/mp4", download=q.get("dl") == "1")
            if u.path == "/thumb":
                p = RUNNER.thumb_path(q.get("id") or "", q.get("mid") or "")
                if not p:
                    return self._send(404, {"error": "chưa có ảnh thu nhỏ"})
                return self._send_file(p, "image/jpeg" if p.lower().endswith((".jpg", ".jpeg")) else "image/png")
            if u.path == "/live":
                return self._send(200, RUNNER.live(q.get("id") or ""))
            if u.path == "/log":
                src = MUSE_LOG if q.get("src") == "muse" else LOG_PATH
                return self._send(200, {"lines": self._tail(src, max(20, min(2000, int(q.get("n") or 300)))), "path": src})
            return self._send(404, {"error": "không có đường dẫn này"})
        except ValueError as e:
            return self._send(400, {"error": str(e)})
        except Exception as e:  # noqa: BLE001
            return self._send(500, {"error": str(e)})

    def do_POST(self):  # noqa: N802
        if not self._local():
            return self._send(403, {"error": "chỉ mở được trên chính máy chạy bộ chạy (127.0.0.1)"})
        if "application/json" not in (self.headers.get("Content-Type") or "").lower():
            return self._send(415, {"error": "cần Content-Type: application/json"})
        u = urllib.parse.urlparse(self.path)
        try:
            b = self._body()
            if u.path == "/jobs":
                return self._send(200, {"jobs": RUNNER.add_jobs(b.get("jobs") or [])})
            if u.path == "/folder":
                return self._send(200, RUNNER.add_folder(b["folder"], b.get("project") or "", int(b.get("duration") or 10), b.get("ratio") or "9:16",
                                                         int(b.get("priority") or 0), bool(b.get("merge_variants", True)), b.get("out_dir") or ""))
            if u.path == "/cancel":
                return self._send(200, {"cancelled": RUNNER.cancel(b.get("ids"), b.get("project"))})
            if u.path == "/retry":
                return self._send(200, {"requeued": RUNNER.retry(b.get("ids"))})
            if u.path == "/accounts/add":
                return self._send(200, RUNNER.add_account(b.get("name") or "", b.get("cookies") or "", b.get("note") or "", b.get("proxy") or ""))
            if u.path == "/accounts/proxy-bulk":
                return self._send(200, RUNNER.proxy_bulk(b.get("lines") or "", bool(b.get("overwrite"))))
            if u.path == "/accounts/limit":
                return self._send(200, RUNNER.set_limit(str(b.get("id") or ""), b.get("until") or 0))
            if u.path == "/accounts/update":
                return self._send(200, RUNNER.update_account(str(b.get("id") or ""), b))
            if u.path == "/accounts/delete":
                return self._send(200, RUNNER.delete_account(str(b.get("id") or "")))
            if u.path == "/accounts/check":
                return self._send(200, RUNNER.check_account(str(b.get("id") or "")))
            if u.path == "/accounts/open":
                return self._send(200, RUNNER.open_browser(str(b.get("id") or "")))
            if u.path == "/reveal":
                return self._send(200, RUNNER.reveal(b))
            return self._send(404, {"error": "không có đường dẫn này"})
        except (KeyError, ValueError, RuntimeError) as e:
            return self._send(400, {"error": str(e)})
        except Exception as e:  # noqa: BLE001
            return self._send(500, {"error": str(e)})


def serve() -> None:
    global RUNNER
    os.makedirs(HOME, exist_ok=True)
    try:
        srv = ThreadingHTTPServer((HOST, PORT), Handler)
    except OSError as e:
        log("cổng", PORT, "đang bận — bộ chạy khác đang chạy?", e)
        sys.exit(2)
    RUNNER = Runner()
    with open(os.path.join(HOME, "runner.pid"), "w") as fh:
        fh.write(str(os.getpid()))
    threading.Thread(target=RUNNER.loop, name="loop", daemon=True).start()
    log(f"API http://{HOST}:{PORT} · web theo dõi http://{HOST}:{PORT}/ · pid {os.getpid()}")
    srv.serve_forever()


def _http(method: str, path: str, body=None, timeout: float = 30):
    data = json.dumps(body or {}).encode("utf-8") if method == "POST" else None
    req = urllib.request.Request(f"http://{HOST}:{PORT}{path}", data=data, method=method, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def ensure_running(wait: float = 25) -> dict:
    """Bộ chạy chưa chạy → bật tiến trình nền tách rời (không cửa sổ), chờ /health."""
    try:
        return _http("GET", "/health", timeout=3)
    except Exception:  # noqa: BLE001
        pass
    exe = sys.executable
    if exe.lower().endswith("pythonw.exe"):
        exe = exe[:-5] + ".exe" if os.path.exists(exe[:-5] + ".exe") else exe
    flags = 0x00000008 | 0x00000200 | 0x08000000 if os.name == "nt" else 0  # DETACHED_PROCESS | NEW_PROCESS_GROUP | NO_WINDOW
    os.makedirs(HOME, exist_ok=True)
    out = open(os.path.join(HOME, "runner.stdout.log"), "a", encoding="utf-8")
    subprocess.Popen([exe, os.path.abspath(__file__), "serve"], cwd=APP_DIR, stdout=out, stderr=out, stdin=subprocess.DEVNULL,
                     creationflags=flags, close_fds=True)
    t0 = time.time()
    while time.time() - t0 < wait:
        time.sleep(1)
        try:
            return _http("GET", "/health", timeout=3)
        except Exception:  # noqa: BLE001
            continue
    raise RuntimeError(f"Không bật được bộ chạy nền — xem {LOG_PATH}")


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    args = sys.argv[1:]
    cmd = args[0] if args else "serve"
    if cmd == "serve":
        serve()
    elif cmd == "submit-folder":
        folder = args[1]
        opt = {k.lstrip("-"): v for k, v in zip(args[2::2], args[3::2])}
        ensure_running()
        r = _http("POST", "/folder", {"folder": folder, "project": opt.get("project", ""), "duration": int(opt.get("duration", 10)),
                                      "ratio": opt.get("ratio", "9:16"), "priority": int(opt.get("priority", 0)), "out_dir": opt.get("out-dir", "")})
        print(json.dumps({k: (len(v) if k == "jobs" else v) for k, v in r.items()}, ensure_ascii=False, indent=1))
    elif cmd == "status":
        print(json.dumps(ensure_running(), ensure_ascii=False, indent=1))
    elif cmd == "dashboard":
        import webbrowser
        h = ensure_running()
        print("Web theo dõi:", h.get("dashboard") or f"http://{HOST}:{PORT}/")
        webbrowser.open(h.get("dashboard") or f"http://{HOST}:{PORT}/")
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
