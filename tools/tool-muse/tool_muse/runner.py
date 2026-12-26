"""Nick và hàng việc của tool-muse (SPEC-tool-muse.md, "Thay đổi hành vi so với bản gốc").

Từ mcp/runner.py của TOOL-MUSE (gói MUSE-VIDEO-JELLY, 25/12/2026). Giữ cách chạy lô (start_batch / run_batch gọi
engine.submit_batch, tạo lại trong thread cũ khi Muse lỗi máy chủ, đọc mốc hết lượt bằng limit_until). Viết lại phần nick,
lịch và phân loại lỗi:
- hệ thống đặt mã nick (PUT /accounts/{id}); không còn nick lấy từ Seedance Studio Pro hay cầu nối chung 1081;
- việc luôn gắn đúng một nick, không bao giờ chạy trên nick khác;
- hết lượt / hết phiên: việc báo lỗi kèm loại và mốc, nick nghỉ, việc đang chờ của nick đó báo cùng lỗi, việc mới bị từ chối.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import re
import shutil
import threading
import time
import traceback
import uuid
from collections.abc import Callable

from .bridges import BridgePool, parse_line
from .engine.muse import parse_cookies
from .files import data_dir, find_ffmpeg
from .proxycheck import check as default_proxy_check
from .redact import redact

BATCH_MAX = 12  # việc tối đa một lô / tài khoản (engine gửi museParallel cùng lúc rồi gom kết quả)
TOOLFAIL_DELAY = 20 * 60  # Muse lỗi công cụ video sau các lần nhắn trong lô → chờ rồi tạo lại trong thread cũ
TOOLFAIL_ROUNDS = 4
RETRY_DELAY = 120  # lỗi khác (đã có thread) → thử lại trong thread cũ sau 2 phút
MAX_ATTEMPTS = 4
LATE_CHECK_SEC = 180  # D41 T3: hết lời nhắc → dò lại thread (chỉ xem) sau chừng này
THREAD_URL_RE = re.compile(r"^https://muse\.ai/thread/[0-9a-f-]{8,}$")  # D41 T5: việc lấy lại video chỉ nhận thread muse.ai
MAX_IMAGES = 9  # engine Muse chỉ đính tối đa 9 ảnh (MAX_REF_IMAGES)
RATIOS = ("9:16", "16:9", "1:1", "4:3", "3:4", "21:9")
ACCOUNT_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
IMAGE_DATA_RE = re.compile(r"^data:image/(jpeg|png|webp);base64,(.+)$", re.S)
IMAGE_EXT = {"jpeg": ".jpg", "png": ".png", "webp": ".webp"}
KINDS = ("video", "image")  # D36: việc tạo video (mặc định) hoặc tạo ảnh
RESULT_TYPES = {".mp4": "video/mp4", ".webp": "image/webp", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
WEEKLY_REASON = "limit tuần"

# Muse báo hết lượt: "try again in 5 hours", "reached its video limit for the last 24 hours", "weekly limit"…
LIMIT_IN_RE = re.compile(
    r"(?:try again|available again|resets?|come back|wait)\D{0,25}?in\s+(?:about\s+|around\s+)?(\d+(?:\.\d+)?)\s*(minute|min|hour|hr|day)s?", re.I
)
LIMIT_WEEK_RE = re.compile(r"week|7[\s-]?days?|seven days", re.I)
LIMIT_DAY_RE = re.compile(r"24[\s-]?hours?|daily|today|tomorrow|per day|a day", re.I)
# 29/10: Muse từ chối "mềm" ("I couldn't generate that version…") → engine tưởng công cụ lỗi, nhắn lại thì "I can't rerun that same…"
# → thread đó không bao giờ ra video: coi là từ chối (gửi lại phải mở thread mới), không xếp lại vào thread cũ
SOFT_REFUSAL_RE = re.compile(
    r"can['’]t (re-?run|run|retry|make|generate|post|create|produce|do|repeat)( that| this| the)? (same|exact)|"  # noqa: RUF001
    r"as (it was )?(described|briefed)|isn['’]t one i can|my answer hasn['’]t changed|"  # noqa: RUF001
    r"without the (printed|bare|hairy)|can['’]t (help|create|generate|make) (with )?that",  # noqa: RUF001
    re.I,
)


def limit_until(msg: str, now: float) -> tuple[float, str]:
    """Lời Muse báo hết lượt → (mở lại lúc, loại limit). Không rõ thì tạm 24 giờ."""
    m = LIMIT_IN_RE.search(msg or "")
    if m:
        n, u = float(m.group(1)), m.group(2).lower()
        sec = n * 60 if u.startswith("min") else n * 3600 if u.startswith(("hour", "hr")) else n * 86400
        return now + max(300.0, sec), "Muse hẹn giờ"
    if LIMIT_WEEK_RE.search(msg or ""):
        return now + 7 * 86400, WEEKLY_REASON
    if LIMIT_DAY_RE.search(msg or ""):
        return now + 86400, "limit 24 giờ"
    return now + 86400, "chưa rõ loại limit, tạm 24 giờ"


class NotFoundError(LookupError):
    """Không có nick / việc này."""


class AccountRestingError(RuntimeError):
    """Nick đang nghỉ (hết lượt / hết phiên): việc mới bị từ chối ngay (API trả 409 kèm info)."""

    def __init__(self, info: dict) -> None:
        super().__init__(info.get("error") or "Nick đang nghỉ")
        self.info = info


def _digest(text: str) -> str:
    return hashlib.sha256(str(text or "").encode("utf-8")).hexdigest()[:24]


def _atomic_write(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(path + ".tmp", path)


def _thread(target: Callable, *args) -> None:
    threading.Thread(target=target, args=args, daemon=True).start()


LOCALE_RE = re.compile(r"^[a-z]{2,3}(-[A-Za-z0-9]{2,8}){0,2}$")
# tên múi giờ IANA ("America/Chicago", "UTC"); không dùng zoneinfo: image slim có thể thiếu dữ liệu múi giờ, Chrome tự kiểm lúc mở
TIMEZONE_RE = re.compile(r"^[A-Za-z_]+(/[A-Za-z0-9_+\-]+){0,2}$")


def _place_of(body: dict) -> tuple[str | None, str | None] | None:
    """(timezone, locale) app gửi kèm (antidetect-audit F4); None khi app không gửi (bản cũ): giữ nguyên như cũ. Sai thì ValueError."""
    if "timezone" not in body and "locale" not in body:
        return None
    timezone, locale = body.get("timezone"), body.get("locale")
    bad_timezone = not isinstance(timezone, str) or len(timezone) > 64 or not TIMEZONE_RE.match(timezone)
    if timezone is not None and bad_timezone:
        raise ValueError("Múi giờ không hợp lệ (dạng America/Chicago).")
    if locale is not None and (not isinstance(locale, str) or not LOCALE_RE.match(locale)):
        raise ValueError("Ngôn ngữ không hợp lệ (dạng en-US).")
    return timezone or None, locale or None


class Runner:
    def __init__(self, engine, *, home: str | None = None, spawn: Callable | None = None, proxy_check: Callable | None = None, bridges=None) -> None:
        self.engine = engine
        self.home = home or data_dir()
        self.spawn = spawn or _thread
        self.proxy_check = proxy_check or default_proxy_check
        self.bridges = bridges if bridges is not None else BridgePool(self.log)
        self.ffmpeg = find_ffmpeg()
        self.lock = threading.RLock()
        self.jobs: dict = {}
        self.accounts: dict = {}
        self.busy: dict = {}  # mã nick → mã lô đang chạy
        self.cancels: dict = {}  # mã việc → Event
        self._dirty = False
        self._stop = threading.Event()
        self._load()

    # ------------------------------------------------------------------ đường dẫn, nhật ký, lưu / nạp
    def path(self, *parts: str) -> str:
        return os.path.join(self.home, *parts)

    def log(self, *a) -> None:
        line = time.strftime("%d/%m %H:%M:%S ") + redact(" ".join(str(x) for x in a))
        try:
            path = self.path("logs", "tool-muse.log")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            if os.path.exists(path) and os.path.getsize(path) > 2_000_000:
                os.replace(path, path + ".1")
            with open(path, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except OSError:
            pass
        print(line, flush=True)

    def _load(self) -> None:
        try:
            with open(self.path("accounts.json"), encoding="utf-8") as fh:
                self.accounts = {a["id"]: a for a in json.load(fh).get("accounts") or [] if isinstance(a, dict) and a.get("id")}
        except (OSError, ValueError):
            self.accounts = {}
        try:
            with open(self.path("jobs.json"), encoding="utf-8") as fh:
                self.jobs = {j["id"]: j for j in json.load(fh).get("jobs") or []}
        except (OSError, ValueError):
            self.jobs = {}
        n = 0
        for j in self.jobs.values():  # tắt giữa chừng → việc đang chạy: dò / tạo lại trong thread cũ, vẫn trên nick của nó
            if j["status"] == "running":
                j.update(status="queued", stage="tool-muse khởi động lại — dò lại thread đã gửi", holdUntil=0)
                n += 1
        if n:
            self.log("khôi phục", n, "việc đang chạy dở")
            self._dirty = True
        for a in self.accounts.values():  # cầu nối SOCKS5 riêng của từng nick sống cùng tiến trình → bật lại
            up, px = a.get("upstream"), a.get("proxy") or {}
            if up and px.get("port"):
                try:
                    self.bridges.start(int(px["port"]), up)
                except (OSError, RuntimeError, ValueError) as e:
                    self.log("không bật lại được cầu nối proxy của", a["id"], e)

    def _save_accounts(self) -> None:
        with self.lock:
            text = json.dumps({"accounts": list(self.accounts.values())}, ensure_ascii=False, indent=1)
        _atomic_write(self.path("accounts.json"), text)

    def save(self, force: bool = False) -> None:
        with self.lock:
            if not (self._dirty or force):
                return
            text = json.dumps({"jobs": list(self.jobs.values())}, ensure_ascii=False)
            self._dirty = False
        _atomic_write(self.path("jobs.json"), text)

    def touch(self) -> None:
        self._dirty = True

    # ------------------------------------------------------------------ nick
    def _cooling(self, acc: dict, kind: str = "video") -> dict:
        """Mốc nghỉ còn hiệu lực cho một loại việc: hết phiên (giữ tới khi có cookie mới) chặn cả hai loại; hết lượt video
        (`cool`) chỉ chặn video, hết lượt ảnh (`imageCool`) chỉ chặn ảnh, giữ tới hạn (D36: Muse tính hai lượt riêng)."""
        cool = acc.get("cool") or {}
        if cool.get("kind") == "logout":
            if cool.get("ck") == acc.get("cookieDigest"):
                return cool
            cool = {}
        if kind == "image":
            cool = acc.get("imageCool") or {}
        return cool if cool and (cool.get("until") or 0) > time.time() else {}

    @staticmethod
    def _limit_info(cool: dict) -> dict:
        kind = cool.get("kind") or "quota"
        if kind == "logout" and cool.get("checkpoint"):  # D37: nghỉ như hết phiên, nhưng nói đúng lý do
            kind, error = "checkpoint", "Meta đang bắt xác minh nick này (auth.meta.com) — cần người làm tay, rồi cookie mới."
        elif kind == "logout":
            error = "Muse đã đăng xuất nick này (cookie hết hạn) — cần cookie mới."
        else:
            when = time.strftime("%d/%m %H:%M", time.localtime(cool.get("until") or 0))
            what = "lượt ảnh" if cool.get("what") == "image" else "lượt"
            error = f"Nick hết {what} ({cool.get('reason') or ''}) tới {when}."
        return {
            "error": error,
            "errorKind": kind,
            "limitUntil": cool.get("until") or 0,
            "limitReason": cool.get("reason") or "",
            "limitMsg": cool.get("msg") or "",
        }

    def _wrap(self, acc: dict) -> dict:
        """Tài khoản cho engine: hồ sơ Chrome theo mã nick."""
        return {
            "id": acc["id"],
            "email": acc["id"],
            "name": acc.get("name") or acc["id"],
            "provider": "muse",
            "cookies": acc.get("cookies") or "",
            "proxy": acc.get("proxy") or {},
            "timezone": acc.get("timezone") or None,  # antidetect-audit F4: nơi Firefox của profile báo
            "locale": acc.get("locale") or None,
        }

    def upsert_account(self, aid: str, body: dict) -> dict:
        if not ACCOUNT_ID_RE.match(aid or ""):
            raise ValueError("Mã nick chỉ gồm chữ thường, số, '-' và '_' (tối đa 64 ký tự).")
        cookies = body.get("cookies")
        raw = cookies if isinstance(cookies, str) else json.dumps(cookies or [], ensure_ascii=False)
        parsed = parse_cookies(raw)
        if not parsed:
            raise ValueError("Không đọc được cookie muse.ai (cần danh sách cookie dạng Playwright).")
        if not any(c.get("name") == "hatch_sess" and c.get("value") for c in parsed):
            raise ValueError("Cookie không có hatch_sess: nick chưa đăng nhập muse.ai.")
        proxy_raw = str(body.get("proxy") or "").strip()
        if not proxy_raw:
            raise ValueError("Thiếu proxy: Muse chặn tạo video khi không đi qua proxy Mỹ.")
        name = str(body.get("name") or aid).strip()[:60] or aid
        place = _place_of(body)
        with self.lock:
            acc = dict(self.accounts.get(aid) or {"id": aid, "createdAt": time.time(), "status": "", "message": ""})
        changed, warn = [], ""
        cookie_digest = _digest(raw)
        if acc.get("cookieDigest") != cookie_digest:
            changed.append("cookies")
            acc.update(cookies=raw, cookieDigest=cookie_digest, cookieCount=len(parsed), status="", message="", checkedAt=0)
            if (acc.get("cool") or {}).get("kind") == "logout":
                acc["cool"] = None  # cookie mới gỡ nghỉ "hết phiên"; hết lượt vẫn giữ tới hạn
        proxy_digest = _digest(proxy_raw)
        if acc.get("proxyDigest") != proxy_digest:
            if aid in self.busy:
                raise ValueError("Nick đang chạy lô, chờ lô xong rồi đổi proxy.")
            warn = self._set_proxy(acc, proxy_raw)
            acc["proxyDigest"] = proxy_digest
            changed.append("proxy")
        if place is not None and (acc.get("timezone"), acc.get("locale")) != place:
            acc["timezone"], acc["locale"] = place
            changed.append("place")
        acc["name"] = name
        with self.lock:
            self.accounts[aid] = acc
        self._save_accounts()
        if changed:
            self.log("nick", aid, "đổi:", ", ".join(changed))
        return {"id": aid, "changed": changed, "proxyExit": acc.get("proxyExit") or {}, "warn": warn}

    def _set_proxy(self, acc: dict, raw: str) -> str:
        """Gắn proxy cho nick (như set_proxy gốc): SOCKS5 có mật khẩu → cầu nối riêng 127.0.0.1:1082…; kiểm IP thoát rồi mới đổi."""
        px = parse_line(raw)
        old_port = int((acc.get("proxy") or {}).get("port") or 0) if acc.get("upstream") else 0
        if px["user"] and px["scheme"] == "socks5":
            with self.lock:
                taken = {int((a.get("proxy") or {}).get("port") or 0) for a in self.accounts.values() if a.get("upstream") and a["id"] != acc["id"]}
            port = self.bridges.free_port(taken | ({old_port} if old_port else set()))
            self.bridges.start(port, px)
            result = self.proxy_check({"scheme": "socks5", "host": "127.0.0.1", "port": port})
            if not result.get("alive"):
                self.bridges.stop(port)
                raise ValueError(f"Proxy {px['host']}:{px['port']} không dùng được ({result.get('error') or 'không kết nối được'}).")
            new, upstream = {"scheme": "socks5", "host": "127.0.0.1", "port": port}, px
        else:
            new = {k: v for k, v in px.items() if v}
            result = self.proxy_check(dict(new))
            if not result.get("alive"):
                raise ValueError(f"Proxy {px['host']}:{px['port']} không dùng được ({result.get('error') or 'không kết nối được'}).")
            upstream = None
        if old_port and old_port != new.get("port"):
            self.bridges.stop(old_port)
        acc.update(
            proxy=new,
            upstream=upstream,
            proxyExit={"ip": result.get("ip") or "", "country": result.get("country") or "", "ms": result.get("ms") or 0, "at": time.time()},
        )
        country = result.get("country") or ""
        return f"IP ra {country}, không phải Mỹ: Muse có thể chặn tạo video." if country and country != "US" else ""

    def _image_limit(self, acc: dict) -> dict:
        cool = acc.get("imageCool") or {}
        if not cool or (cool.get("until") or 0) <= time.time():
            return {}
        return {"limitUntil": cool.get("until") or 0, "limitReason": cool.get("reason") or "", "limitMsg": cool.get("msg") or ""}

    def account_view(self, aid: str) -> dict:
        with self.lock:
            acc = self.accounts.get(aid)
            if acc is None:
                raise NotFoundError("Không có nick này.")
            cool = self._cooling(acc)
            info = self._limit_info(cool) if cool else {"errorKind": "", "limitUntil": 0, "limitReason": "", "limitMsg": ""}
            return {
                "id": aid,
                "name": acc.get("name") or aid,
                "status": acc.get("status") or "",
                "message": acc.get("message") or "",
                "limitUntil": info["limitUntil"],
                "limitKind": info["errorKind"],
                "limitReason": info["limitReason"],
                "limitMsg": info["limitMsg"],
                "imageLimit": self._image_limit(acc),
                "busy": aid in self.busy,
                "proxyExit": acc.get("proxyExit") or {},
            }

    def check_account(self, aid: str) -> dict:
        with self.lock:
            acc = self.accounts.get(aid)
            if acc is None:
                raise NotFoundError("Không có nick này.")
            if aid in self.busy:
                return {"status": "busy", "message": "Nick đang chạy lô — chưa kiểm lúc này."}
            wrapped = self._wrap(acc)
        try:
            res = self.engine.check_account(wrapped)
        except Exception as e:  # noqa: BLE001 — lỗi mạng / proxy / trình duyệt: báo lại, không đổi trạng thái nick
            return {"status": "error", "message": redact(str(e))[:300]}
        status = res.get("status") or ""
        with self.lock:
            acc = self.accounts.get(aid)
            if acc is not None and status in ("ready", "die"):
                acc.update(status=status, message=res.get("message") or "", checkedAt=time.time())
                if status == "die":
                    acc["cool"] = {
                        "until": 0,
                        "reason": "cookie hết hạn",
                        "kind": "logout",
                        "msg": res.get("message") or "",
                        "at": time.time(),
                        "ck": acc.get("cookieDigest"),
                    }
                elif (acc.get("cool") or {}).get("kind") == "logout":
                    acc["cool"] = None
        self._save_accounts()
        return {"status": status, "message": redact(res.get("message") or "")}

    # ------------------------------------------------------------------ việc
    def add_job(self, spec: dict) -> str:
        aid = str(spec.get("account_id") or "")
        with self.lock:
            acc = self.accounts.get(aid)
        if acc is None:
            raise ValueError("Chưa có nick này trong tool-muse: gửi PUT /accounts/{id} trước.")
        prompt = str(spec.get("prompt") or "").strip()
        if not prompt:
            raise ValueError("Câu lệnh trống.")
        recheck = str(spec.get("recheck") or "").strip()  # D41 T5: lấy lại video đã có trong thread này
        if recheck and not THREAD_URL_RE.match(recheck):
            raise ValueError("recheck phải là URL thread muse.ai (https://muse.ai/thread/…).")
        images = spec.get("images") or []
        if not isinstance(images, list) or len(images) > MAX_IMAGES:
            raise ValueError(f"Tối đa {MAX_IMAGES} ảnh tham chiếu.")
        decoded = []
        for k, src in enumerate(images, 1):
            m = IMAGE_DATA_RE.match(str(src or ""))
            if not m:
                raise ValueError(f"Ảnh {k}: chỉ nhận data URL JPG/PNG/WEBP.")
            try:
                decoded.append((IMAGE_EXT[m.group(1)], base64.b64decode(m.group(2), validate=False)))
            except (binascii.Error, ValueError):
                raise ValueError(f"Ảnh {k}: base64 hỏng.") from None
        kind = str(spec.get("kind") or "video")
        if kind not in KINDS:
            raise ValueError("Loại chỉ nhận " + ", ".join(KINDS) + ".")
        duration = 0  # ảnh không có thời lượng
        if kind == "video":
            try:
                duration = int(spec.get("duration") or 10)
            except (TypeError, ValueError):
                raise ValueError("Thời lượng phải là số giây.") from None
            if not 4 <= duration <= 30:
                raise ValueError("Thời lượng từ 4 tới 30 giây.")
        ratio = str(spec.get("ratio") or "9:16")
        if ratio not in RATIOS:
            raise ValueError("Khung chỉ nhận " + ", ".join(RATIOS) + ".")
        with self.lock:
            cool = None if recheck else self._cooling(acc, kind)  # dò lại thread không tạo gì, không tốn lượt
        if cool:
            raise AccountRestingError(self._limit_info(cool))
        jid = "j-" + uuid.uuid4().hex[:12]
        folder = self.path("jobs", jid)
        os.makedirs(folder, exist_ok=True)
        paths = []
        for k, (ext, data) in enumerate(decoded, 1):
            p = os.path.join(folder, f"anh-{k}{ext}")
            with open(p, "wb") as fh:
                fh.write(data)
            paths.append(p)
        now = time.time()
        job = {
            "id": jid,
            "status": "queued",
            "stage": "Chờ tới lượt",
            "progress": 0,
            "error": "",
            "errorKind": "",
            "limitUntil": 0,
            "limitReason": "",
            "limitMsg": "",
            "kind": kind,
            "prompt": prompt,
            "duration": duration,
            "ratio": ratio,
            "refs": {"images": paths, "names": [""] * len(paths)} if paths else None,
            "ref": str(spec.get("ref") or "")[:80],
            "accountId": aid,
            "conv": "",
            "attempts": 0,
            "toolfailRounds": 0,
            "holdUntil": 0,
            "result": None,
            "createdAt": now,
            "startedAt": 0,
            "finishedAt": 0,
        }
        if recheck:  # D41 T5: chỉ xem thread, nhận thẻ có sẵn; không gửi gì, không dò lại muộn, không thử lại
            job.update(conv=recheck, checkOnly=True, waitedOnce=True, lateChecked=True, anyBrief=True, stage="Chờ dò lại thread")
        with self.lock:
            self.jobs[jid] = job
            self.touch()
        self.save()
        self.log("thêm việc", jid, "cho", aid, job["ref"])
        return jid

    def job_view(self, j: dict) -> dict:
        r = j.get("result") or {}
        return {
            "id": j["id"],
            "kind": j.get("kind") or "video",
            "status": j["status"],
            "stage": j.get("stage") or "",
            "progress": j.get("progress", 0),
            "thread": j.get("conv") or "",
            "error": j.get("error") or "",
            "errorKind": j.get("errorKind") or "",
            "limitUntil": j.get("limitUntil") or 0,
            "limitReason": j.get("limitReason") or "",
            "limitMsg": j.get("limitMsg") or "",
            "account": j.get("accountId") or "",
            "duration": r.get("duration"),
            "width": r.get("width"),
            "height": r.get("height"),
            "contentType": self._result_type(r) if r else "",
            "note": r.get("note") or "",  # D41 (N12): Muse's words on a fallback video
            "ref": j.get("ref") or "",
            "attempts": j.get("attempts", 0),
        }

    def list_jobs(self, ids: list[str]) -> list[dict]:
        with self.lock:
            return [self.job_view(self.jobs[i]) for i in ids if i in self.jobs]

    @staticmethod
    def _result_type(result: dict) -> str:
        ctype = str(result.get("contentType") or "")
        if ctype:
            return ctype
        return RESULT_TYPES.get(os.path.splitext(str(result.get("path") or result.get("file") or ""))[1].lower(), "application/octet-stream")

    def result_file(self, jid: str) -> tuple[str, str]:
        """Tệp kết quả của việc đã xong (video hoặc ảnh) và Content-Type của nó."""
        with self.lock:
            j = self.jobs.get(jid)
            if j is None:
                raise NotFoundError("Không có việc này.")
            r = dict(j.get("result") or {})
        path = r.get("path") or ""
        if j["status"] != "done" or not os.path.isfile(path):
            raise NotFoundError("Việc chưa có kết quả.")
        return path, self._result_type(r)

    def video_path(self, jid: str) -> str:
        """Tên cũ, chỉ cho việc video (GET /jobs/{id}/video)."""
        with self.lock:
            j = self.jobs.get(jid)
            if j is None:
                raise NotFoundError("Không có việc này.")
            kind = j.get("kind") or "video"
        if kind != "video":
            raise NotFoundError("Việc này không có video.")
        try:
            return self.result_file(jid)[0]
        except NotFoundError:
            raise NotFoundError("Việc chưa có video.") from None

    def ack(self, jid: str) -> None:
        """Hệ thống đã lưu video (hoặc đã nhận lỗi) → xóa video, ảnh và việc khỏi tool-muse."""
        with self.lock:
            j = self.jobs.get(jid)
            if j is None:
                raise NotFoundError("Không có việc này.")
            if j["status"] in ("queued", "running"):
                raise ValueError("Việc chưa xong; hủy trước rồi mới xóa.")
            path = (j.get("result") or {}).get("path") or ""
            del self.jobs[jid]
            self.touch()
        if path and os.path.isfile(path):
            os.remove(path)
        shutil.rmtree(self.path("jobs", jid), ignore_errors=True)
        self.save()

    def cancel(self, jid: str) -> None:
        with self.lock:
            j = self.jobs.get(jid)
            if j is None:
                raise NotFoundError("Không có việc này.")
            if j["status"] in ("queued", "running"):
                ev = self.cancels.get(jid)
                if ev:
                    ev.set()
                j.update(status="cancelled", stage="", finishedAt=time.time())
                self.touch()
        self.save()

    # ------------------------------------------------------------------ lịch
    def start(self) -> None:
        self.spawn(self.loop)

    def stop(self) -> None:
        self._stop.set()

    def loop(self) -> None:
        self.log("bộ chạy bắt đầu ·", getattr(self.engine, "label", "?"), "· ffmpeg", bool(self.ffmpeg))
        while not self._stop.wait(2):
            try:
                self.schedule()
                self.save()
            except Exception:  # noqa: BLE001 — vòng lặp không được chết
                self.log("lỗi vòng lặp:", traceback.format_exc()[-600:])

    def schedule(self) -> None:
        """Mỗi nick lấy việc của chính nó, theo thứ tự gửi. Không bao giờ đưa việc sang nick khác."""
        now = time.time()
        with self.lock:
            waiting = sorted(
                (j for j in self.jobs.values() if j["status"] == "queued" and (j.get("holdUntil") or 0) <= now), key=lambda j: j.get("createdAt", 0)
            )
            groups: dict = {}
            for j in waiting:
                groups.setdefault(j.get("accountId") or "", []).append(j)
            starts = []
            for aid, jobs in groups.items():
                acc = self.accounts.get(aid)
                if acc is None:
                    for j in jobs:
                        self._fail(j, "Nick không còn trong tool-muse.", "other")
                    continue
                ready = []
                for j in jobs:
                    cool = self._cooling(acc, j.get("kind") or "video")
                    if cool:  # hết lượt (của đúng loại việc) / hết phiên → báo ngay, không chờ
                        info = self._limit_info(cool)
                        self._fail(j, info["error"], info["errorKind"], info)
                    else:
                        ready.append(j)
                if ready and aid not in self.busy:
                    starts.append((acc, ready[:BATCH_MAX]))
        for acc, jobs in starts:
            self.start_batch(acc, jobs)

    def _fail(self, j: dict, msg: str, kind: str, info: dict | None = None) -> None:
        j.update(status="failed", stage="", error=redact(msg)[:1500], errorKind=kind, finishedAt=time.time(), holdUntil=0)
        if info:
            j.update(limitUntil=info.get("limitUntil") or 0, limitReason=info.get("limitReason") or "", limitMsg=info.get("limitMsg") or "")
        self.touch()
        self.log("lỗi", kind, j["id"], j.get("ref") or "", j.get("conv") or "-", redact(msg)[:200])  # D40 (N2): kèm thread

    @staticmethod
    def _after_late_check(j: dict, msg: str) -> str:
        """D41 T3: việc đã được dò lại muộn mà vẫn không có video → câu gốc (hết lời nhắc) kèm ghi chú đã dò lại."""
        if j.get("lateChecked") and j.get("stalledMsg"):
            return f"{j['stalledMsg']} (đã dò lại thread sau 3 phút)"
        return msg

    def _requeue(self, j: dict, delay: float, stage: str) -> None:
        j.update(status="queued", stage=stage, progress=0, holdUntil=time.time() + delay)
        self.touch()

    def start_batch(self, acc: dict, jobs: list) -> None:
        bid = "b-" + uuid.uuid4().hex[:8]
        tasks = []
        with self.lock:
            self.busy[acc["id"]] = bid
            for j in jobs:
                j.update(status="running", stage="Chờ lượt trong lô", progress=2, startedAt=j.get("startedAt") or time.time(), error="")
                j["attempts"] = j.get("attempts", 0) + 1
                self.cancels[j["id"]] = threading.Event()
                t = {
                    "id": j["id"],
                    "kind": j.get("kind") or "video",
                    "prompt": j["prompt"],
                    "duration": j["duration"],
                    "ratio": j["ratio"],
                    "source": "muse",
                    "model": "meta_muse",
                    "mode": "image" if j.get("refs") else "text",
                    "refs": j.get("refs"),
                    "refSet": "",
                    "outDir": self.path("videos"),
                }
                if j.get("conv"):  # tạo lại / dò lại trong thread cũ — luôn cùng nick
                    t["retryConv"] = {"conv": j["conv"], "accountId": acc["id"]}
                if j.get("checkOnly"):  # D40 (N3): dò lại sau khi quá giờ chờ — engine không gửi lời tạo lại
                    t["checkOnly"] = True
                if j.get("anyBrief"):  # D41 T5: tìm tin gốc bằng "Video brief:" (không dựng lại được câu lệnh)
                    t["anyBrief"] = True
                tasks.append(t)
            self.touch()
            wrapped = self._wrap(acc)
        images = sum(1 for t in tasks if t["kind"] == "image")
        what = f"{len(tasks) - images} video, {images} ảnh" if images else f"{len(tasks)} video"
        self.log(f"lô {bid}: {what} trên nick {acc['id']}")
        self.spawn(self.run_batch, bid, acc["id"], wrapped, tasks)

    def run_batch(self, bid: str, aid: str, wrapped: dict, tasks: list) -> None:
        resolved: set = set()
        settings = {"videoDir": self.path("videos"), "maxWaitMin": 20, "pollMs": 3000, "ffmpeg": self.ffmpeg}

        def progress(tid, p, stage=None, meta=None):
            with self.lock:
                j = self.jobs.get(tid)
                if not j or j["status"] != "running" or tid in resolved:
                    return
                if p is not None:  # D40 (N8): trong một lượt chạy tiến độ chỉ tăng (_requeue mới đặt về 0)
                    j["progress"] = max(int(j.get("progress") or 0), round(float(p)))
                if stage:
                    j["stage"] = stage
                if meta and meta.get("conv"):
                    j["conv"] = meta["conv"]
                self.touch()

        def done(tid, result):
            with self.lock:
                if tid in resolved:
                    return
                resolved.add(tid)
                j = self.jobs.get(tid)
                if not j:
                    return
                keep = ("file", "path", "sizeMb", "duration", "width", "height", "contentType", "note")  # D41: note
                r = {k: v for k, v in dict(result or {}).items() if k in keep}
                j.update(status="done", progress=100, stage="", result=r, finishedAt=time.time(), holdUntil=0, error="", errorKind="")
                if (result or {}).get("conv"):
                    j["conv"] = result["conv"]
                self.touch()
            self.log("xong", tid, "→", r.get("file"))

        def error(tid, msg, kind=None, meta=None):
            with self.lock:
                if tid in resolved:
                    return
                resolved.add(tid)
                j = self.jobs.get(tid)
                if not j:
                    return
                if meta and meta.get("conv"):
                    j["conv"] = meta["conv"]
                self._on_error(j, aid, str(msg or "Lỗi không rõ"), kind)

        try:
            self.engine.submit_batch(tasks, wrapped, settings, progress, done, error, {t["id"]: self.cancels[t["id"]] for t in tasks})
        except Exception as e:  # noqa: BLE001 — lỗi cả lô: báo cho từng việc chưa có kết quả
            name = type(e).__name__
            kind = getattr(e, "kind", None) or ("quota" if name == "QuotaExceeded" else "logout" if name == "LoggedOut" else None)
            self.log(f"lô {bid} lỗi:", name, str(e)[:300])
            for t in tasks:
                error(t["id"], str(e) or name, kind)
        finally:
            with self.lock:
                for t in tasks:  # engine kết thúc mà chưa trả lời việc nào → xếp lại (dò thread cũ nếu có), vẫn nick đó
                    if t["id"] not in resolved:
                        j = self.jobs.get(t["id"])
                        if j and j["status"] == "running":
                            self._requeue(j, 30, "Lô kết thúc mà chưa có kết quả — dò lại thread / gửi lại")
                    self.cancels.pop(t["id"], None)
                self.busy.pop(aid, None)
                self.touch()
            self.log(f"lô {bid} kết thúc")

    def _on_error(self, j: dict, aid: str, msg: str, kind) -> None:
        """Phân loại lỗi một việc (gọi khi đang giữ self.lock). Không bao giờ đưa việc sang nick khác."""
        if j["status"] == "cancelled":
            return
        msg = redact(msg)
        acc = self.accounts.get(aid) or {}
        now = time.time()
        if kind == "quota":
            field = "imageCool" if j.get("kind") == "image" else "cool"  # D36: lượt ảnh và lượt video tính riêng
            prev = acc.get(field) or {}
            if not (prev.get("kind") == "quota" and (prev.get("until") or 0) > now):  # cả lô cùng báo → chỉ ghi lần đầu
                until, label = limit_until(msg, now)
                acc[field] = {"until": until, "reason": label, "kind": "quota", "msg": msg[:600], "at": now}
                if field == "imageCool":
                    acc[field]["what"] = "image"
                self.spawn(self._save_accounts)
            info = self._limit_info(acc[field]) if acc else {"errorKind": "quota"}
            self._fail(j, "Muse báo hết lượt: " + msg, "quota", info)
            return
        if kind == "checkpoint":  # D37: Meta giữ nick ở bước xác minh — nghỉ như hết phiên (tới khi cookie đổi), không thử lại
            acc.update(status="die", message="Meta bắt xác minh (auth.meta.com).")
            acc["cool"] = {
                "until": 0,
                "reason": "Meta bắt xác minh",
                "kind": "logout",
                "checkpoint": True,
                "msg": msg[:600],
                "at": now,
                "ck": acc.get("cookieDigest"),
            }
            self.spawn(self._save_accounts)
            self._fail(j, msg, "checkpoint", self._limit_info(acc["cool"]))
            return
        if kind == "logout":
            acc.update(status="die", message="Cookie hết hạn (muse.ai đã đăng xuất).")
            acc["cool"] = {"until": 0, "reason": "cookie hết hạn", "kind": "logout", "msg": msg[:600], "at": now, "ck": acc.get("cookieDigest")}
            self.spawn(self._save_accounts)
            self._fail(j, msg, "logout", self._limit_info(acc["cool"]))
            return
        if kind != "refusal" and SOFT_REFUSAL_RE.search(msg) and not re.search(r"\b50[234]\b|upstream", msg, re.I):
            kind, msg = "refusal", "Muse từ chối nội dung (nhắn lại vẫn từ chối): " + msg
        if kind == "refusal":
            self._fail(j, msg, "refusal")
            return
        if kind == "stalled":  # D39 (L12): engine đã nhắc đủ số lần trong thread; chạy lại cả lượt chỉ lặp lại đúng chuyện đó
            if j.get("conv") and not j.get("lateChecked"):  # D41 T3: Muse từng làm xong video 3 phút sau khi tool bỏ cuộc
                j["lateChecked"], j["checkOnly"], j["waitedOnce"], j["stalledMsg"] = True, True, True, msg
                j["attempts"] = max(0, j.get("attempts", 1) - 1)
                self._requeue(j, LATE_CHECK_SEC, "Dò lại thread sau 3 phút (Muse có thể làm xong muộn, không gửi lại)")
                return
            self._fail(j, self._after_late_check(j, msg), "other")
            return
        if kind == "waited":  # D40 (N3): quá giờ chờ → dò lại đúng thread đó MỘT lần, chỉ xem; không "thử lại (n/4)", không tốn lượt
            if j.get("conv") and not j.get("waitedOnce"):
                j["waitedOnce"], j["checkOnly"] = True, True
                j["attempts"] = max(0, j.get("attempts", 1) - 1)
                self._requeue(j, 60, "Dò lại thread đã gửi một lần (quá giờ chờ, không gửi lại)")
                return
            self._fail(j, self._after_late_check(j, msg), "other")
            return
        if kind == "toolfail" and j.get("conv") and j.get("toolfailRounds", 0) < TOOLFAIL_ROUNDS:
            j["toolfailRounds"] = j.get("toolfailRounds", 0) + 1
            when = time.strftime("%H:%M", time.localtime(now + TOOLFAIL_DELAY))
            round_no = f"{j['toolfailRounds']}/{TOOLFAIL_ROUNDS}"
            self._requeue(j, TOOLFAIL_DELAY, f"Muse lỗi máy chủ — tự tạo lại trong thread cũ lúc {when} (vòng {round_no})")
            return
        if kind in ("recheck", "requeue"):
            self._requeue(j, 60 if kind == "recheck" else 5, "Dò lại thread đã gửi" if kind == "recheck" else "Xếp lại")
            if kind == "requeue":
                j["attempts"] = max(0, j.get("attempts", 1) - 1)
            return
        if kind != "input" and j.get("attempts", 0) < MAX_ATTEMPTS:  # như bản gốc: lỗi khác thử lại, vẫn nick đó
            self._requeue(j, RETRY_DELAY if j.get("conv") else 10, f"Lỗi — thử lại ({j.get('attempts', 0)}/{MAX_ATTEMPTS}): {msg[:120]}")
            return
        self._fail(j, msg, "toolfail" if kind == "toolfail" else "other")
