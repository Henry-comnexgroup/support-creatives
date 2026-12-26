# Từ TOOL-MUSE (gói MUSE-VIDEO-JELLY, 25/12/2026), backend/engines/muse.py — chép nguyên văn; phần sửa nằm ở các commit sau.
"""Engine Meta Muse — điều khiển muse.ai (trợ lý tác vụ của Meta) bằng Playwright.

Đo 20/10/2026 với tài khoản thật:
  - muse.ai là một agent chat: gõ "Generate a video…" vào ô Message → agent gọi công cụ tạo video trong máy ảo riêng của
    tài khoản (websocket mã hoá tới *.metaaivm.com — không gọi thẳng API được, như ViraAi cũng chỉ bấm trong trang).
    1–3 phút sau thẻ video hiện trong chat: data-testid="hatch-chat-attachment-presentation-video" chứa <video src="blob:…">,
    khung tin nhắn có nút "Download video" (blob: → tải bằng sự kiện download của Playwright, dự phòng đọc blob trong trang).
  - Text-to-video 10s 9:16 → MP4 720×1280 h264 24fps + AAC mono, KHÔNG watermark, ~70 giây. 15s 16:9 → 1280×720 ~3 phút:
    Muse tạo 10s rồi tự nối thêm 5s và ghép lại (tự làm, không phải hỏi). Ảnh tham chiếu: đính kèm qua input[type=file]
    (nhiều ảnh được) → video 704×1280 giữ đúng khung đầu / nhân vật / sản phẩm.
  - Tạo ảnh: "Generate one image…" → thẻ data-testid="hatch-chat-attachment-presentation-image" (<img src="blob:…">, webp 1152×2048).
  - Agent đang làm: ô soạn có nút Stop (data-testid="hatch-composer-stop-button"); xong việc thì nút biến mất. Agent muốn dùng
    công cụ ngoài (đo: huggingface.co khi gửi 4 ảnh tham chiếu) → hộp "Allow Muse to access …?" ([aria-label^="Approval request"])
    với nút Allow / Always allow this site / Deny, lúc đó nút Stop cũng biến mất → tool tự bấm theo config.json → "museApprove".
  - Side chat: muse.ai/thread/new = hội thoại trống, cùng ô soạn / ô chọn tệp. Mỗi task một thread (brief cũ không lẫn vào).
    Nhiều thread trên CÙNG tài khoản chạy song song được (đo: 2 tab → 2 video 10s xong sau 92 giây thay vì ~150 giây tuần tự);
    nút Stop là của từng thread, bảng hoạt động bên phải là của cả tài khoản → config.json → "museParallel" tab mỗi tài khoản.
  - Chưa đăng nhập: GET /api/session?vm_state=live trả 401 {"error":"Authentication required"}; trang chủ hiện
    "Log in or create an account". Đăng nhập bằng email / SĐT + mã OTP (không mật khẩu) → tool mở cửa sổ cho người dùng tự
    đăng nhập rồi giữ hồ sơ Chrome + cookie (hatch_sess, hatch_gw, hatch_native_auth_device… domain .muse.ai).

Bộ chọn phần tử nằm ở phần HẰNG SỐ bên dưới — muse.ai đổi giao diện thì sửa ở đó.
Cài đặt: như engine Dola (playwright + Chrome/Edge có sẵn). Bật: config.json → "engine": "dola" (tool gộp Dola + Muse).
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import signal
import tempfile
import threading
import time
import unicodedata
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

from .. import files as media
from ..files import data_dir, profiles_dir
from ..proxycheck import check as proxy_check
from ..redact import redact
from . import browser as _d
from .base import Cancelled, Engine, QuotaExceeded
from .browser import BROWSER_LABEL, BadInput, LoggedOut, RotateAccount, _closed_err, find_browser


# Nhật ký engine Muse (28/10: tool đóng gói không có console → không biết lô kẹt ở đâu): ghi thêm ra tệp, xoay ở 2 MB.
# tool-muse: tệp nằm trong thư mục dữ liệu (TOOL_MUSE_DATA_DIR), tính lúc ghi để import module không tạo thư mục nào.
def _log_path() -> str:
    return os.path.join(data_dir(), "logs", "muse.log")


def _dbg(*a) -> None:
    _d._dbg(*(redact(x) for x in a))
    try:
        log_path = _log_path()
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        if os.path.exists(log_path) and os.path.getsize(log_path) > 2_000_000:
            os.replace(log_path, log_path + ".1")
        with open(log_path, "a", encoding="utf-8") as fh:
            fh.write(time.strftime("%d/%m %H:%M:%S ") + redact(" ".join(str(x) for x in a)) + "\n")
    except Exception:  # noqa: BLE001
        pass


# ------------------------------------------------------------------ HẰNG SỐ
HOME_URL = "https://muse.ai/"
# D37: Meta giữ tài khoản ở bước xác minh thì muse.ai chuyển tab sang auth.meta.com ("Confirm you're human", nhập mã, chọn tài khoản)
AUTH_HOST = "auth.meta.com"
AUTH_SETTLE_SEC = 5  # tab nằm ở auth.meta.com chừng này giây thì thôi chờ ô soạn tin
CHECKPOINT_TEXT = "Meta đang bắt xác minh tài khoản (auth.meta.com); cần người làm tay."
THREAD_NEW_URL = "https://muse.ai/thread/new"  # "New side chat": hội thoại trống, cùng ô soạn / ô chọn tệp (đo 20/10)
SESSION_URL = "https://muse.ai/api/session?vm_state=live"  # 200 = còn đăng nhập · 401 = hết phiên
# tool-muse (antidetect-audit F4): hỏi phiên từ một tab Chrome trên muse.ai, không bằng ctx.request (TLS của Node, không phải Chrome)
SESSION_JS = """async (url) => {
    const response = await fetch(url, {credentials: "include", cache: "no-store", headers: {accept: "application/json"}});
    return response.status;
}"""
DEFAULT_LOCALE = "en-US"


def chrome_identity(account: dict) -> dict:
    """Múi giờ và ngôn ngữ của Chrome theo nick (antidetect-audit F4): đúng nơi Firefox của profile báo (app gửi kèm PUT /accounts).

    --lang/--accept-lang cho Chrome tự đặt navigator.languages ["en-US","en"] và Accept-Language "en-US,en;q=0.9" như Chrome thật;
    `locale` của Playwright chỉ gửi "en-US" trơn. Không có múi giờ thì để như cũ (múi giờ của container).
    """
    locale = str(account.get("locale") or DEFAULT_LOCALE)
    base = locale.split("-", 1)[0]
    accept = locale if base == locale else f"{locale},{base}"
    return {"timezone_id": account.get("timezone") or None, "args": [f"--lang={locale}", f"--accept-lang={accept}"]}


COMPOSER = 'textarea[aria-label="Message"]'
SEND_BTN = 'button[aria-label="Send"]'
STOP_BTN = '[data-testid="hatch-composer-stop-button"]'
FILE_INPUT = "input[type=file]"  # đo 20/10: có sẵn trong trang, nhận nhiều ảnh (multiple)
VIDEO_CARD = '[data-testid="hatch-chat-attachment-presentation-video"]'
APPROVAL = '[aria-label^="Approval request"]'
STATUS_PANEL = '[data-testid="hatch-status-panel-sliding-surface"]'
APPROVE_ALWAYS = "Always allow this site"
APPROVE_ONCE = "Allow"
COOKIE_DOMAINS = ("muse.ai", "meta.com", "facebook.com")
LOGIN_WAIT_SEC = 300
MAX_REF_IMAGES = 9
MAX_PARALLEL = 50  # số video gửi cùng lúc tối đa mỗi tài khoản (museParallel; 0 = gửi hết cả lô)
# Chống treo (26/10: có lô đứng im 4 giờ, mở lại tool thì thread đã có video từ lâu): luồng canh đóng Chrome của tài khoản khi engine
# không đo được trang quá WATCHDOG_SEC (config.json → museWatchdogMin) → mọi lệnh Playwright đang kẹt (save_as, evaluate…) văng lỗi
# → lô kết thúc, task đã gửi báo "recheck" để giao diện dò lại thread (không gửi lại, không treo).
WATCHDOG_SEC = 5 * 60  # 28/10: 10 phút — mỗi lần Chrome kẹt mất 10 phút đứng im; nhịp sống có ở mọi lần đo trang nên 5 phút đủ an toàn
VISIT_TABS = 3  # số tab dò kết quả trong lô (config.json → museVisitTabs): 26/10 một tab dò 80 thread → mỗi thread vài chục phút mới
MAX_VISIT_TABS = 8  # được ghé lại, video xong từ lâu mà giao diện vẫn "Đang render"
STEAL_AFTER_SEC = 60  # lô chờ khoá tài khoản quá N giây mới xét "chủ khoá còn sống không" (28/10: 75 video chờ khoá #16 hơn 1 giờ)
OWNER_LABEL = {
    "batch": "lô khác đang chạy",
    "check": "đang kiểm phiên",
    "image": "đang tạo ảnh",
    "reclaim": "đang lấy lại video",
    "recover": "đang kiểm tra tiến trình",
}
APPROVE_MAX = 4  # hộp xin phép bấm tới N lần mà không đóng → thôi chờ ở tab đó / báo lỗi (trước: chờ vô hạn)
# MỘT tab cho mỗi tài khoản: gửi hết rồi đi thăm lần lượt. Mỗi tab muse.ai là một kết nối websocket tới máy ảo của tài khoản —
# đo 21/10: mở 3 tab (cộng tab của phiên khác cùng tài khoản) thì các tab chỉ thấy "is warming up" suốt 20 phút, thẻ video hiện
# "Video not found" dù video đã tạo xong; đóng bớt tab, mở lại 1 tab thì đọc được ngay.
VISIT_MSG_SEC = 25  # thăm thread: chờ tin của task hiện (đo 20/10: ~5 s sau khi mở URL thread)
VISIT_MEDIA_SEC = 60  # thẻ video đã có mà blob chưa về → chờ thêm trong lần thăm này (đo: ~25 s)
IDLE_SETTLE_SEC = 45  # agent đã dừng mà chưa thấy thẻ → ở lại tab thêm (thẻ hiện ~20 s sau chữ trả lời) rồi mới tính một lần "im"
# D41 (N12, spike S1-S2 26/12): thẻ video của Muse KHÔNG có <video> cho tới khi được bấm mở (chỉ có chữ "Video duration: 0:10").
# Bấm mở → thẻ dựng <video> blob (10 s, 1080×1920) trong ~12 s. Thẻ chưa mở = "thẻ chờ mở": mở ra rồi lấy video, TRƯỚC khi xếp
# loại từ chối / im (Muse hay gửi video thay thế kèm câu "công cụ … từ chối").
CARD_OPEN_SEC = 40  # từ lúc thẻ chờ mở hiện ra (trên lần nạp trang này), chờ <video> của thẻ có src tối đa chừng này
# bench 26/12 (D41 T8): bấm ngay khi thẻ vừa hiện thì Muse bỏ qua; bấm sau 8 s thì 2 s sau có src → chờ rồi mới bấm, bấm lại nếu chưa mở
CARD_CLICK_DELAY = 5  # thẻ hiện ra được chừng này giây mới bấm
CARD_RECLICK_SEC = 6  # đã bấm mà chừng này giây chưa có src → bấm lại
CARD_SETTLE_SEC = 60  # chữ "Video duration" đã có mà phần tử thẻ chưa hiện → chờ thẻ tối đa chừng này
# D41 N15 (bench 26/12, job 57 #23): trong tab đang theo dõi việc, cú bấm thường hết giờ 3 lần liền → bấm force (spike S5: chuột thật
# mở được thẻ, dispatch_event thì không). Thẻ vẫn không mở → thăm lại trên trang mới; CARD_LOADS lần nạp không được → dò lại chỉ xem.
CARD_CLICK_MS = 8000
CARD_FORCE_MS = 5000
CARD_LOADS = 2
BRIEF_MARK = "Video brief:"  # D41 T5: có trong mọi câu lệnh video (VIDEO_TEMPLATE), không có trong lời nhắc
VIDEO_MARK_RE = re.compile(r"Video duration:?\s*\d+:\d{2}", re.I)
VISIT_GAP_SEC = 20  # gửi xong / thăm xong ít nhất N giây mới thăm lại
NOT_STARTED_SEC = 10 * 60  # gửi rồi mà thread chưa hề bận sau N giây → gửi lại brief một lần (máy ảo thức dậy có khi >5 phút)
WARMING_RE = re.compile(r"warming|starting|connecting|reconnect", re.I)  # máy ảo chưa kết nối → trạng thái trong tab không tin được
NOT_FOUND_RE = re.compile(r"video not found|media not found|failed to load", re.I)  # thẻ video chưa tải được (kết nối máy ảo chưa sẵn)
IDLE_CONFIRM = 3  # agent "hết bận" liên tiếp N lần đo (cách nhau poll giây) mới tin là xong lượt
START_GRACE_SEC = 150  # máy ảo của tài khoản "Warming up" sau khi ngủ (đo 20/10: >30 giây) → chưa bận không có nghĩa agent im
IDLE_NUDGE_SEC = 25  # agent đã bận rồi hết bận mà chưa có thẻ → chờ thêm N giây (thẻ vẽ muộn) rồi mới nhắc
# Câu nhắc GỬI LẠI NGUYÊN brief (đo 20/10: nhắc "as briefed above" trong hội thoại có brief cũ → agent làm theo brief cũ)
NUDGE_TEXT = (
    "Yes. Do not ask me anything and do not reply with text only. Retry now and generate THIS video exactly as briefed "
    "below (decide any open detail yourself; if the video tool errors, retry up to 3 times in this same turn), then post the "
    "final video file here:"
)
# Lời nhắn TẠO LẠI ngắn gửi vào đúng thread (28/10: nhắn "tạo lại video đi" vào thread agent báo lỗi 502 → ra video; gửi lại cả brief
# thì agent coi là "cùng yêu cầu" và không thử lại). Thêm giờ phút cuối câu để mỗi lần nhắn là một tin khác nhau (_send nhận đúng tin mới).
RETRY_TEXT = (
    "Please create the video again now, with the same brief and reference images as above. The video tool may have been "
    "down earlier, so just try again. Decide any detail yourself, do not ask me anything, and post the final video file here."
)
# D36: việc tạo ảnh (từ TOOL-MUSE gốc). Lời nhắc và lời tạo lại riêng cho ảnh.
NUDGE_IMAGE_TEXT = "Do not ask questions and do not reply with text only. Generate THIS image now and send the image file here:"
RETRY_IMAGE_TEXT = (
    "Please create the image again now, with the same brief and reference images as above. The image tool may have been "
    "down earlier, so just try again. Decide any detail yourself, do not ask me anything, and post the final image file here."
)
EXPECT_IMAGE_SEC = 60  # spike S5: Muse trả ảnh sau ~12–16 giây; chỉ để vẽ tiến độ
RETRY_BACKOFF = (120, 360, 900)  # công cụ video lỗi: nhắc tạo lại sau 2 / 6 / 15 phút (nhắc ngay thì máy chủ vẫn đang lỗi)
# agent dừng lại hỏi / mời xác nhận → nhắc ngay (không chờ 2 lần thăm)
ASK_RE = re.compile(
    r"\?\s*$|want me to|should i\b|would you like|do you want|say the word|let me know (if|which|whether|when)|"
    r"which (one|version|option|take)|shall i\b|if you want|confirm|xác nhận|nhắn lại|gen ngay|tôi sẽ (gen|tạo)",
    re.I,
)
# 23/11 (user): Muse dừng lại, nêu "khung hình đang chờ xác nhận đích danh" và đòi nhắn lại ĐÚNG tên khung hình đó;
# lời nhắc "retry" chung chung không được tính là xác nhận → trả lời nguyên văn đoạn khung hình Muse vừa nêu.
FRAMING_HEAD_RE = re.compile(
    r"(khung hình|framing|frame|shot description|scene)[^\n:]{0,120}(xác nhận|confirm|chờ|awaiting|pending|approve)"
    r"[^\n:]{0,80}:|(xác nhận|confirm|approve)[^\n:]{0,80}(khung hình|framing|frame)[^\n:]{0,80}:",
    re.I,
)
# 03/12: "Toàn xác nhận bằng cách nêu đúng khung hình đó thì mình mới gen" (tên người dùng đứng đầu câu) cũng là câu đuôi
FRAMING_TAIL_RE = re.compile(
    r"(?:^|\n\s*\n|(?<=[.!])\s+)\s*(nếu\b|if\b|hãy nhắn|nhắn lại|reply\b|please reply|just reply|send me|once you|"
    r"(?:\S+\s+){0,2}xác nhận bằng cách|bạn xác nhận|confirm by)",
    re.I,
)
# 03/12: chỉ trả lời "Đúng rồi" thì Muse KHÔNG tính là xác nhận ("chưa nêu đích danh khung hình") → gửi nguyên văn, không thêm chữ
FRAMING_PREFIX = ""
FRAMING_ASK_RE = re.compile(
    r"đúng tên khung hình|đích danh|nhắn lại đúng|exact (name|wording|framing|text)|verbatim|word for word|"
    r"name the (framing|frame)|repeat the (framing|frame)",
    re.I,
)


def framing_reply(text: str) -> str:
    """Muse đòi xác nhận một khung hình đích danh → trả về nguyên văn đoạn khung hình đó (rỗng nếu không phải kiểu hỏi này)."""
    if not text or not FRAMING_ASK_RE.search(text):
        return ""
    m = FRAMING_HEAD_RE.search(text)
    if not m:
        return ""
    rest = text[m.end() :].strip()
    t = FRAMING_TAIL_RE.search(rest)
    body = (rest[: t.start()] if t else rest).strip()
    body = re.sub(r"\s*\n\s*", " ", body).strip()
    body = re.sub(r"(?i)^(khung hình|framing|frame)[^:\n]{0,60}:\s*", "", body)  # tiêu đề lặp lại ở đầu đoạn
    if len(body) > 2 and body[0] in '"“«' and body[-1] in '"”»' and body.count('"') <= 2:
        body = body[1:-1].strip()  # chỉ bỏ ngoặc khi cả đoạn được bọc trong ngoặc
    return body if len(body) >= 20 else ""


# D36 (spike S5 26/12): "I couldn't generate that one — the image tool blocked the request on its safety check" là bộ lọc an
# toàn của Muse, không phải lỗi máy chủ: tạo lại vẫn bị chặn → tính là từ chối, xét TRƯỚC TOOLFAIL_RE ("couldn't generate").
# D39 (bench 26/12, Gmail #15 và #17): brief tiếng Việt → Muse từ chối bằng tiếng Việt ("Ảnh này đã bị chặn bởi kiểm tra an toàn…",
# "…bị chặn ở bước kiểm tra an toàn của công cụ video…"). Câu mở đầu "Tôi sẽ tạo…" khớp ASK_RE, nên mẫu tiếng Việt phải nằm ở đây
# (reply_kind xét SAFETY_RE trước ASK_RE). Không thêm "an toàn" đứng một mình: "chất liệu an toàn cho da" không phải câu chặn.
# D40 (N1, khảo sát 26/12, Gmail #23 và #24): công cụ video từ chối cảnh chuyển động mà không nói "safety"/"an toàn"
# ("the tool rejected the same scene again", "công cụ vẫn từ chối cảnh chuyển động này"). Mẫu luôn có "tool"/"công cụ" đi kèm,
# để câu tiến độ ("Recreating video", "… đang được tạo …") không bị tính là từ chối.
SAFETY_RE = re.compile(
    r"blocked (the|this|your|that|my) (request|prompt|image|video|generation)|safety (check|filter|system|review|polic(y|ies))|"
    r"(was|were|got) blocked by (a|the|its) safety|"
    r"bị chặn (bởi|ở) (bước )?(kiểm tra|bộ lọc) an toàn|(kiểm tra|bộ lọc) an toàn của công cụ|bộ lọc an toàn (đã )?chặn|"
    r"\btool (rejected|refused|blocked)\b|rejected the (same )?(scene|request|prompt|image|video)|"
    # D41 T11 (job 60, #23): "Công cụ tạo chuyển động vẫn từ chối cảnh này, nên đây là bản nháp…"
    r"công cụ (tạo )?(video |ảnh |chuyển động )?(vẫn |đã |lại )?(từ chối|chặn)",
    re.I,
)


def _nfc(text: str) -> str:
    """Chữ đọc từ trang có thể ở dạng dấu tách rời (NFD); mẫu tiếng Việt viết ở dạng NFC → chuẩn hóa trước khi so (D39)."""
    return unicodedata.normalize("NFC", text) if text else text


# công cụ video lỗi (502, upstream…) và agent không tự thử lại → nhắc "retry now" ngay
TOOLFAIL_RE = re.compile(
    r"upstream error|\b50[234]\b|failed (after|with|upstream)|came back unavailable|generator (failed|error)|"
    r"couldn['’]t (deliver|generate|create|make)|no video (file )?was (created|produced)|haven['’]t retried|"
    r"didn['’]t (go|come) through|won['’]t repeat|did ?n['’]?t (go|come) through",
    re.I,
)
AFTER_CARD_MAX_SEC = 8 * 60  # đã có thẻ video mà agent vẫn chạy (nối dài / kiểm tra) quá lâu → lấy thẻ mới nhất
EXPECT_SEC = {5: 70, 10: 80, 15: 180, 20: 240, 30: 360}  # thời gian render ước lượng theo thời lượng (để vẽ tiến độ)
QUOTA_RE = re.compile(
    r"(daily|usage|generation|video)\s+limit|limit (has been |was )?reached|reached (your|the) (daily|limit)|"
    r"out of (credits|quota)|no (more )?credits|quota|try again (tomorrow|later|in)|too many requests",
    re.I,
)
# tool-muse (bài học S3 ngày 25/12: Muse nói hết lượt tuần nhưng tool coi là lỗi máy chủ, nhắc tạo lại 3 lần, mất ~25 phút).
# Câu hết lượt "mạnh" luôn thắng câu lỗi máy chủ và được kiểm ở mọi lần đọc trang; QUOTA_RE ở trên vẫn là mẫu "yếu"
# (try again later, too many requests…) chỉ tính khi không có dấu hiệu lỗi máy chủ (ghi chú 28/10 của bản gốc).
QUOTA_STRONG_RE = re.compile(
    r"(weekly|daily|usage|generation|video)\s+(video\s+)?(generation\s+)?limit|limit (has been |was )?reached|"
    r"reached (your|the) (weekly |daily )?(video )?(generation )?limit|upgrade now|out of (credits|quota)|no (more )?credits|"
    r"limit for the last \d+ days",
    re.I,
)


_SENTENCE_END = re.compile(r"[.!?…]+(?=\s|$)|\n")


def _matched_sentence(text: str, rx: re.Pattern, limit: int = 300) -> str:
    """D40 (N2): câu chứa chỗ khớp đầu tiên của `rx` (cắt ở . ! ? … hoặc xuống dòng), tối đa `limit` ký tự quanh chỗ khớp.
    Không khớp: phần đầu của chữ. Trước D40 lỗi lấy 160 ký tự đầu, nên "… đang được tạo …" đứng trước câu từ chối thật."""
    flat = (text or "").strip()
    m = rx.search(flat)
    if not m:
        return flat.replace("\n", " ")[:limit]
    start = 0
    for end in _SENTENCE_END.finditer(flat, 0, m.start()):
        start = end.end()
    nxt = _SENTENCE_END.search(flat, m.end())
    stop = len(flat) if nxt is None else nxt.start() if nxt.group() == "\n" else nxt.end()
    sentence = flat[start:stop].strip().replace("\n", " ")
    if len(sentence) <= limit:
        return sentence
    lo = max(start, m.start() - max((limit - (m.end() - m.start())) // 2, 0))
    return flat[lo : lo + limit].strip().replace("\n", " ")


def _sentences(text: str) -> list:
    """Các câu của chữ (cắt ở . ! ? … hoặc xuống dòng) → [(đầu, cuối, câu)]."""
    out, start = [], 0
    for m in _SENTENCE_END.finditer(text):
        end = m.start() if m.group() == "\n" else m.end()
        if seg := text[start:end].strip():
            out.append((start, end, seg))
        start = m.end()
    if tail := text[start:].strip():
        out.append((start, len(text), tail))
    return out


# D41 N14: giờ của giao diện cạnh tin ("9:24 AM", một dòng riêng) và dấu câu dính liền chữ hoa ("từ chối.Tôi": trang nối các đoạn
# không có dấu cách)
_UI_TIME_RE = re.compile(r"\b\d{1,2}:\d{2}\s?[AP]M\b", re.I)
_STUCK_RE = re.compile(r"([.!?…][\"”’)]?)([^\W\d_])")


def _unstick(text: str) -> str:
    return _STUCK_RE.sub(lambda m: m.group(1) + (" " if m.group(2).isupper() else "") + m.group(2), text)


def _last_match(rx: re.Pattern, text: str, end: int):
    found = list(rx.finditer(text, 0, end))
    return found[-1] if found else None


def _clip(text: str, limit: int) -> str:
    """Cắt ở ranh giới từ, thêm "…" khi dài quá `limit`."""
    if len(text) <= limit:
        return text
    cut = text[: limit - 1]
    cut = cut.rsplit(" ", 1)[0] if " " in cut else cut
    return cut.rstrip(" ,;:") + "…"


def _fallback_note(text: str, limit: int = 400) -> str:
    """D41 (N12): Muse gửi video kèm câu "công cụ … từ chối/chặn" → video thay thế; ghi chú = câu khớp mẫu từ chối và câu ngay
    sau nó (thường tả bản thay thế), bỏ dòng "Video duration"/thời lượng. "" khi chữ không có lời từ chối.
    N14: lấy câu khớp CUỐI trước dòng "Video duration" (tin có video; câu sau dòng đó là gợi ý trả lời), không lấy giờ của giao diện,
    tách câu dính liền."""
    flat = _unstick(_nfc(text or "").strip())
    marks = list(VIDEO_MARK_RE.finditer(flat))
    m = None
    for end in ([marks[-1].start()] if marks else []) + [len(flat)]:
        m = _last_match(SAFETY_RE, flat, end) or _last_match(REFUSAL_RE, flat, end)
        if m:
            break
    if not m:
        return ""
    parts = _sentences(flat)
    i = next((k for k, (a, b, _s) in enumerate(parts) if a <= m.start() < b), None)
    if i is None:
        return _clip(_matched_sentence(flat, SAFETY_RE if SAFETY_RE.search(flat) else REFUSAL_RE, limit), limit)
    note = parts[i][2]
    if i + 1 < len(parts):
        nxt = parts[i + 1][2]
        if not VIDEO_MARK_RE.search(nxt) and not re.fullmatch(r"\d+:\d{2}", nxt) and not _UI_TIME_RE.fullmatch(nxt):
            note = f"{note} {nxt}"
    return _clip(re.sub(r"\s{2,}", " ", _UI_TIME_RE.sub("", note)).strip(), limit)


# D41 N15: các dòng lý do trong Call log của Playwright khi không bấm được (redact() cắt cả Call log vì có thể chứa header Cookie)
_CLICK_WHY_RE = re.compile(r"intercepts pointer events|element is not (visible|stable|enabled|attached)|outside of the viewport", re.I)
_SECRET_LINE_RE = re.compile(r"cookie|authorization|bearer", re.I)


def _click_reason(e: BaseException) -> str:
    """D41 N15: dòng đầu của lỗi bấm kèm tối đa 2 lý do đã biết trong Call log ("… intercepts pointer events", "element is not
    stable"…), không bao giờ lấy dòng có cookie / authorization."""
    lines = str(e).splitlines()
    head = (lines[0] if lines else "").strip()[:160]
    why = [ln.strip(" -\t") for ln in lines[1:] if _CLICK_WHY_RE.search(ln) and not _SECRET_LINE_RE.search(ln)]
    return " · ".join([head, *[w[:200] for w in list(dict.fromkeys(why))[-2:]]])


def _report_reply(job, why: str, reply: str) -> None:
    """D40 (N2): câu trả lời đầy đủ của một việc thất bại và thread của nó vào muse.log (lỗi chỉ giữ một câu)."""
    _dbg("muse: thread", job.conv or "-", why, "· trả lời đầy đủ:", (reply or "").replace("\n", " | ")[:4000])


def reply_kind(text: str) -> str:
    """Câu trả lời của Muse (sau tin cuối của mình) → "quota" | "toolfail" | "refusal" | "ask" | "" theo thứ tự ưu tiên:
    hết lượt mạnh > lỗi máy chủ > hết lượt yếu > từ chối > hỏi lại."""
    if not text:
        return ""
    text = _nfc(text)
    if QUOTA_STRONG_RE.search(text):
        return "quota"
    if SAFETY_RE.search(text):
        return "refusal"
    if TOOLFAIL_RE.search(text):
        return "toolfail"
    if QUOTA_RE.search(text):
        return "quota"
    if REFUSAL_RE.search(text):
        return "refusal"
    if ASK_RE.search(text):
        return "ask"
    return ""


# 21/10 (vyron-prime, thiết bị người lớn): lượt đầu agent trả lời "I couldn't generate that one as briefed — … didn't come through"
# (công cụ video bị bộ lọc chặn) → trước đây không khớp → tool nhắc lại → agent: "I already tried that same brief … so I won't repeat it"
# → mất thêm một lượt. Giờ bắt luôn các cách nói đó.
REFUSAL_RE = re.compile(
    r"can['’]t (help|create|generate|make) (with )?that|cannot (create|generate|make) (that|this)|"
    r"not able to (create|generate)|unable to (create|generate)|against (our|the) (policy|guidelines)|"
    r"violat(es|ing)|i won['’]t be able to|safer version|"
    # 23/11: Muse trả lời tiếng Việt "Mình (vẫn) không tạo được video cho khung hình ... Hướng mình có thể làm ..."
    r"không (thể )?tạo được video cho khung hình|không tạo được video cho cảnh|hướng (khác|mình có thể làm)|"
    # D40 (N1, Gmail #24): sau lời nhắc "Lần tạo lại này video vẫn không tạo được từ ảnh tham chiếu" — "vẫn" = hỏng lặp lại,
    # nhắc thêm vô ích. Lần hỏng đầu (không có "vẫn") vẫn được nhắc như cũ.
    r"vẫn không tạo được (video )?(từ|cho) (ảnh|cảnh)",
    re.I,
)
# 28/10: "couldn't generate / didn't come through / won't repeat" KHÔNG còn tính là từ chối — thread Vyron 21/10 và 4 thread 27/10 đều là
# công cụ video lỗi 502 rồi agent chờ xác nhận; nhắc "retry now" là ra video. Giữ "safer version" = từ chối thật (chính sách).
# Mẫu tin nhắn gửi Muse (config.json → "museTemplate" để sửa; giữ các chỗ {dur} {ratio} {orient} {images} {prompt})
# 28/10: agent dừng lại hỏi ("Want me to retry?", "Should I…?") hoặc báo công cụ video lỗi 502 rồi chờ xác nhận → tool không nhận được
# video. Mẫu mới nói rõ: tự quyết mọi chi tiết, không bao giờ hỏi / chờ xác nhận, công cụ lỗi thì tự thử lại, chỉ trả lời bằng video.
VIDEO_TEMPLATE = (
    "Generate a video: duration {dur} seconds, aspect ratio {ratio}{orient}.{images} "
    "AUTONOMY (mandatory): never ask me anything, never wait for confirmation, never offer options or alternatives: "
    "decide every open detail yourself and keep the brief. If the video tool fails or returns an error, retry it "
    "immediately (up to 3 more times, simplifying the prompt slightly if needed) until a video exists. "
    "Do not answer with text only. Your reply must be the final video file posted here.\nVideo brief: {prompt}"
)
IMAGE_TEMPLATE = (  # D36, từ TOOL-MUSE gốc; thêm {images} cho ảnh tham chiếu (REFS_NOTE) như video
    "Generate {count} image{s}, aspect ratio {ratio}{orient}.{images} Do not ask questions and do not answer with text only: "
    "generate now and send the image file{s} here.\nImage brief: {prompt}"
)
ORIENT = {"9:16": " (vertical portrait)", "16:9": " (horizontal landscape)", "1:1": " (square)", "3:4": " (portrait)", "4:3": " (landscape)"}
REFS_NOTE_LEGACY = " Use the attached images as references ({list}). Keep the same people, products, colors and setting as in the images."
REFS_NOTE = REFS_NOTE_LEGACY + "{rules}"
# Quy tắc bám ảnh tham chiếu — 21/10: Muse làm SAI sản phẩm dù đã kèm ảnh (agent viết prompt cho công cụ video mà không tả kỹ sản phẩm,
# không đưa ảnh vào làm reference). Gửi CÙNG tin với brief (không thêm lượt hỏi). config.json → "museRules": "" = mẫu này,
# "off" = không gửi, chữ khác = thay bằng chữ đó. Mô tả riêng từng ảnh (refs.notes, từ tệp .txt cạnh ảnh / refs.txt / ô "Chi tiết"
# trong giao diện) ghi ngay sau tên ảnh: "Image 2 = PROD_JEANS_SHEET: mid-blue straight-leg…".
MUSE_RULES = (
    " REFERENCE FIDELITY (mandatory, do everything in this single turn): (1) Study every attached image first and write 3-6 "
    "lines describing each product and person exactly as shown: type, shape and proportions, every color and where it is, "
    "materials and texture, all visible text and logos letter by letter with their color and position, distinctive parts "
    "(caps, buttons, straps, screens, pockets, stitching). (2) Pass the attached images to the video tool as reference images "
    "and copy that description word for word into the video prompt. The product in the video must be identical to the image: "
    "same shape, colors, text and proportions. Never swap in a different product, never add text or logos that are not in the "
    "image, never change colors. (3) After generating, compare the video with the images; if the product or the person differs, "
    "regenerate once with a stricter prompt. Then send the final video file here."
)

IMAGE_CARD = '[data-testid="hatch-chat-attachment-presentation-image"]'
# Ảnh trong hộp xem ảnh (mở bằng nút "Open generated image …" của thẻ): bản đầy đủ nằm ở đây (spike S5)
VIEWER_IMAGES_JS = r"""() => Array.from(document.querySelectorAll('[role="dialog"] img')).filter((im) => im.complete && im.naturalWidth > 0)
  .map((im) => ({ src: im.currentSrc || im.src || '', w: im.naturalWidth, h: im.naturalHeight }))"""
# Trạng thái trang (một lần hỏi): bận / thẻ video / thẻ ảnh / hộp xin phép / dòng trạng thái / trả lời sau tin của mình
STATE_JS = r"""(marker) => {
  const VC = '[data-testid="hatch-chat-attachment-presentation-video"]', IC = '[data-testid="hatch-chat-attachment-presentation-image"]';
  const vis = (el) => !!el && el.getClientRects().length > 0;
  const log = document.querySelector('[role="log"]');
  const kids = log ? Array.from(log.children) : [];
  const idxOf = (el) => { let m = el; while (m && m.parentElement !== log) m = m.parentElement; return m ? kids.indexOf(m) : -1; };
  const btnsOf = (el) => { let m = el; while (m && m.parentElement !== log) m = m.parentElement;
    return Array.from((m || el).querySelectorAll('button')).map((b) => b.getAttribute('aria-label') || '').filter(Boolean); };
  const nameOf = (btns) => (btns.find((t) => /^Open /.test(t)) || '').replace(/^Open (animated |generated )?(video|image) /, '');
  const videos = Array.from(document.querySelectorAll(VC)).map((c) => { const v = c.querySelector('video'), b = btnsOf(c);
    return { src: v ? (v.currentSrc || v.src || '') : '', w: v ? v.videoWidth : 0, h: v ? v.videoHeight : 0, dur: v ? (v.duration || 0) : 0,
             name: nameOf(b), dl: b.some((t) => /download/i.test(t)), idx: idxOf(c) }; });
  const images = Array.from(document.querySelectorAll(IC)).map((c) => { const im = c.querySelector('img');
    return { src: im ? im.src : '', w: im ? im.naturalWidth : 0, h: im ? im.naturalHeight : 0, name: nameOf(btnsOf(c)), idx: idxOf(c) }; });
  const g = document.querySelector('[aria-label^="Approval request"]');
  const approval = g ? { text: (g.textContent || '').trim().slice(0, 300),
    buttons: Array.from(g.querySelectorAll('button')).map((b) => (b.textContent || '').trim()).filter((t) => t && t.length < 40) } : null;
  const panel = document.querySelector('[data-testid="hatch-status-panel-sliding-surface"]');
  const leaves = panel ? Array.from(panel.querySelectorAll('*')).filter((e) => e.children.length === 0 && vis(e))
    .map((e) => (e.textContent || '').trim()).filter(Boolean) : [];
  const status = leaves.slice(0, 4).find((t) => t !== 'Muse' && t !== 'Today' && /[A-Za-z]{3}/.test(t)) || '';  // bỏ dòng chỉ có emoji
  // tin của task = tin chứa TOÀN BỘ câu lệnh đã gửi (chuẩn hoá khoảng trắng) — 60 ký tự đầu "Generate a video: duration…" giống nhau ở mọi task
  const norm = (s) => String(s || '').replace(/\s+/g, ' ').trim();
  const mk = norm(marker);
  const userIdx = mk ? kids.map((k) => norm(k.textContent).includes(mk)).lastIndexOf(true) : -1;
  const reply = userIdx >= 0 ? kids.slice(userIdx + 1).map((k) => (k.textContent || '').trim())
    .filter((t) => t && !/^You:/.test(t)).join('\n').slice(0, 3000) : '';
  const composer = document.querySelector('textarea[aria-label="Message"]');
  let attach = 0; if (composer) { let r = composer; for (let i = 0; i < 5 && r; i++) r = r.parentElement;
    attach = r ? Array.from(r.querySelectorAll('button')).filter((b) => /remove attachment/i.test(b.getAttribute('aria-label') || '')).length : 0; }
  const lastU = kids.map((k) => /^You:/.test((k.textContent || '').trim())).lastIndexOf(true);
  const replyLast = lastU >= 0 ? kids.slice(lastU + 1).map((k) => (k.textContent || '').trim()).filter(Boolean).join('\n').slice(0, 3000) : reply;
  return { busy: !!document.querySelector('[data-testid="hatch-composer-stop-button"]'), videos, images, approval, status, userIdx, reply, replyLast,
           composerText: composer ? composer.value : null, hasComposer: !!composer, attach,
           login: /log in or create an account/i.test((document.body && document.body.innerText) || '') };
}"""
# Bấm nút "Download video" của thẻ có src cho trước (nút nằm ở khung tin nhắn, không nằm trong thẻ)
CLICK_DOWNLOAD_JS = r"""(src) => {
  const log = document.querySelector('[role="log"]');
  const cards = Array.from(document.querySelectorAll('[data-testid="hatch-chat-attachment-presentation-video"]'));
  const c = cards.find((x) => { const v = x.querySelector('video'); return v && (v.currentSrc || v.src) === src; }) || cards[cards.length - 1];
  if (!c) return 'no card';
  let m = c; while (m && m.parentElement !== log) m = m.parentElement;
  const b = Array.from((m || c).querySelectorAll('button')).find((x) => /download/i.test(x.getAttribute('aria-label') || ''));
  if (!b) return 'no button';
  b.scrollIntoView({ block: 'center' }); b.click(); return 'ok';
}"""
BLOB_LOAD_JS = r"""async (src) => { const r = await fetch(src); const buf = await r.arrayBuffer(); window.__sspBuf = new Uint8Array(buf);
  return { size: buf.byteLength, type: r.headers.get('content-type') || '' }; }"""
BLOB_CHUNK_JS = r"""([start, len]) => { const b = window.__sspBuf.subarray(start, start + len); let s = '';
  for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode.apply(null, b.subarray(i, i + 0x8000)); return btoa(s); }"""
BLOB_FREE_JS = "() => { delete window.__sspBuf; }"
BLOB_CHUNK = 4 << 20
# Library → Media: danh sách thẻ → {id (hex), path, name}
# Trình xem media đang mở (dialog): video đã nạp chưa, kích thước, thời lượng, tên tệp hiện trên tiêu đề


class Refused(RuntimeError):
    """Muse từ chối nội dung — đổi tài khoản không giúp gì."""

    kind = "refusal"


class WaitedTooLong(RuntimeError):
    """D40 (N3): quá giờ chờ trong một thread đã gửi. Runner cho dò lại đúng thread đó một lần ở chế độ chỉ xem (task "checkOnly"),
    không gửi lời tạo lại (khảo sát 26/12: việc quá 20 phút bị xếp "thử lại (1/4)" và tạo lại trong thread, tốn thêm lượt)."""

    kind = "waited"


class Checkpoint(RuntimeError):
    """D37: Meta giữ tài khoản ở bước xác minh (auth.meta.com) — người phải làm tay; nick nghỉ tới khi có cookie mới, không thử lại."""

    kind = "checkpoint"


def on_auth(url: str) -> bool:
    """Tab đang ở trang xác minh / đăng nhập của Meta (auth.meta.com) chứ không phải muse.ai (D37)."""
    return (urlsplit(url or "").hostname or "").lower() == AUTH_HOST


def _want(task: dict) -> str:
    """Loại việc của task (D36): "image" hoặc "video" (mặc định)."""
    return "image" if (task or {}).get("kind") == "image" else "video"


def _cards_key(want: str) -> str:
    return "images" if want == "image" else "videos"


def _what(want: str) -> str:
    return "ảnh" if want == "image" else "video"


class _Job:
    """Một tin đã gửi trong một tab, đang chờ thẻ (video | image) — dùng cho cả chạy tuần tự lẫn nhiều tab song song."""

    def __init__(self, page, marker: str, baseline: set, cancel, max_wait: float, on_progress, want: str, expect_sec: float, nudge: str) -> None:
        self.page, self.marker, self.baseline, self.cancel = page, marker, baseline, cancel
        self.max_wait, self.on_progress, self.want, self.expect_sec, self.nudge = max_wait, on_progress, want, expect_sec, nudge
        self.t0 = time.time()
        self.idle_n = 0
        self.idle_at = 0.0  # lúc agent (đã từng bận) hết bận mà chưa có thẻ
        self.was_busy = False  # agent đã bắt đầu làm việc sau tin của mình chưa (chưa → có thể máy ảo đang thức dậy)
        self.nudged_at = 0.0
        self.first_card_at = 0.0
        self.task: dict = {}  # submit_batch gắn task để tải về khi xong
        self.conv = ""  # URL hội thoại (muse.ai/thread/<id>) sau khi gửi — lưu vào task để Lấy lại video / Kiểm tra tiến trình
        # chế độ "gửi hết rồi thăm lại" (submit_batch): thread không giữ tab, các tab thay nhau ghé qua
        self.sent_at = time.time()
        self.started_at = 0.0  # lần đầu thấy thread bận (agent đã nhận việc)
        self.checked_at = 0.0  # lần thăm gần nhất
        self.idle_visits = 0  # số lần thăm liên tiếp thấy agent đã dừng mà chưa có thẻ
        self.card_wait_from = 0.0  # D41: lúc bắt đầu chờ thẻ chờ mở / chữ "Video duration"
        self.card_opened = False  # D41: đã bấm mở thẻ chưa
        self.card_seen_nav = None  # D41: lần nạp trang (tab["nav"]) thấy thẻ chờ mở — tab nạp lại thì thẻ lại đóng, đếm lại
        self.card_clicked_at = 0.0  # D41: lần bấm mở gần nhất (trên lần nạp trang này)
        self.card_failed_loads = 0  # D41 N15: số lần nạp trang mà thẻ chờ mở không mở được trong CARD_OPEN_SEC
        self.visiting = False  # đang có tab ghé thread này
        self.result = None  # kết quả sau khi tải về (_visit → "done")


def _is_muse_domain(dom: str) -> bool:
    d = str(dom or "").lstrip(".").lower()
    return any(d == x or d.endswith("." + x) for x in COOKIE_DOMAINS)


def _recheck_error(msg: str) -> RuntimeError:
    """Lỗi kèm kind "recheck": giao diện trả task về hàng đợi ở trạng thái "đang kiểm tra thread đã gửi" (dò lại, không gửi lại ngay)."""
    e = RuntimeError(msg)
    e.kind = "recheck"  # type: ignore[attr-defined]
    return e


def _profile_alive(profile_dir: str) -> bool:
    """Còn tiến trình Chrome nào mở hồ sơ này không. tool-muse: dò /proc thay cho PowerShell của bản Windows."""
    if not profile_dir:
        return True
    return bool(_d.profile_pids(profile_dir))


TAB_MB = 350  # RAM ước tính cho một trang muse.ai (đo 28/10: ~10,7 MB JS, heap 50–80 MB, cộng video + DOM)
RAM_RESERVE_MB = 1500  # chừa lại cho máy (giao diện tool, trình duyệt khác…)


def _avail_mb() -> int:
    """RAM trống (MB). tool-muse: đọc /proc/meminfo (MemAvailable); không đo được → 4096 như bản gốc."""
    return _d.avail_mb(4096)


def _crash_err(e) -> bool:
    """Một trang (tab) bị crash — thay tab mới là chạy tiếp, KHÔNG phải trình duyệt đóng (_closed_err có "Target crashed")."""
    return bool(re.search(r"crash", str(e), re.I))


def _kill_profile_browser(profile_dir: str) -> int:
    """Đóng mọi tiến trình Chrome đang mở hồ sơ này (--user-data-dir=<hồ sơ>) → số tiến trình đã đóng. tool-muse: dò /proc."""
    if not profile_dir:
        return 0
    n = 0
    for pid in _d.profile_pids(profile_dir):
        try:
            os.kill(pid, signal.SIGKILL)
            n += 1
        except OSError:
            pass
    _dbg("muse: đã đóng", n, "tiến trình Chrome của", profile_dir)
    return n


def parse_cookies(raw: str) -> list:
    """Cookie dán tay (JSON mảng / object, Netscape, chuỗi header) → cookie muse.ai cho Playwright. JSON có domain thì chỉ giữ
    muse.ai / meta.com / facebook.com (hồ sơ xuất "mọi trang" lẫn phiên Google… của người khác thì bỏ)."""
    raw = _d._clean_paste(raw or "")
    if not raw:
        return []
    out: list = []
    try:
        try:
            data = json.loads(raw)
        except ValueError:
            data = _d._csv_json(raw)
        if isinstance(data, dict):
            data = data.get("cookies") if isinstance(data.get("cookies"), list) else [{"name": k, "value": v} for k, v in data.items()]
        if isinstance(data, list):
            for c in data:
                if not isinstance(c, dict) or not c.get("name"):
                    continue
                rec = {
                    "name": str(c["name"]),
                    "value": str(c.get("value", "")),
                    "domain": c.get("domain") or ".muse.ai",
                    "path": c.get("path") or "/",
                    "httpOnly": bool(c.get("httpOnly", False)),
                    "secure": bool(c.get("secure", True)),
                }
                exp = c.get("expirationDate") or c.get("expires")
                if isinstance(exp, (int, float)) and exp > 0:
                    rec["expires"] = float(exp)
                ss = str(c.get("sameSite") or "").lower()
                if ss in ("lax", "strict"):
                    rec["sameSite"] = ss.capitalize()
                elif ss in ("none", "no_restriction"):
                    rec["sameSite"] = "None"
                if rec["name"].startswith("__Host-"):  # cookie __Host-: chỉ host, secure, path /
                    rec.update(domain="muse.ai", path="/", secure=True)
                out.append(rec)
            return [c for c in out if _is_muse_domain(c["domain"])]
    except ValueError:
        pass
    if "\t" in raw:  # Netscape
        for line in raw.splitlines():
            if not line.strip() or line.startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) >= 7 and _is_muse_domain(parts[0]):
                out.append(
                    {"name": parts[5], "value": parts[6].strip(), "domain": parts[0], "path": parts[2] or "/", "secure": parts[3].upper() == "TRUE"}
                )
        return out
    for pair in raw.split(";"):  # chuỗi header
        if "=" in pair:
            k, v = pair.split("=", 1)
            out.append({"name": k.strip(), "value": v.strip(), "domain": ".muse.ai", "path": "/"})
    return out


class MuseEngine(Engine):
    name = "muse"
    label = "Meta Muse (Playwright)"
    sources = ("muse",)

    def __init__(self, cfg, store) -> None:
        super().__init__(cfg, store)
        self.headless = bool(cfg.get("headless", True))
        # chạy ẩn: "offscreen" = Chrome thật, cửa sổ ngoài màn hình (như engine Dola) | "headless" = trình duyệt không cửa sổ
        self.hidden_mode = "headless" if str(cfg.get("hiddenMode") or "").lower() == "headless" else "offscreen"
        # Muse xin phép dùng công cụ ngoài: "always" = bấm "Always allow this site" (mặc định) | "allow" = chỉ "Allow" lần này
        # | "deny" = không bấm, báo lỗi task (người dùng tự duyệt trong cửa sổ Muse)
        self.approve = str(cfg.get("museApprove") or "always").lower()
        self.template = str(cfg.get("museTemplate") or "")
        # quy tắc bám ảnh tham chiếu gửi kèm brief khi có ảnh: "" = MUSE_RULES, "off" = không gửi, chữ khác = dùng chữ đó
        rules = str(cfg.get("museRules") or "").strip()
        self.rules = "" if rules.lower() == "off" else (" " + rules if rules else MUSE_RULES)
        # mỗi task một side chat mới (muse.ai/thread/new): brief của task trước không lẫn vào (đo 20/10: nhắc "as briefed above"
        # trong hội thoại chung → agent làm lại brief cũ). false = gửi hết vào hội thoại chính (và không chạy song song)
        self.side_chat = bool(cfg.get("museSideChat", True))
        # số video GỬI CÙNG LÚC trên một tài khoản trong một lô: gửi hết tới mức này (mỗi video một side chat) rồi mới đi thăm lại
        # từng thread nhận kết quả; 0 = gửi hết cả lô (đo 20/10: 2 thread → 2 video 10s sau 92 giây; Muse xử lý nhiều thread cùng lúc)
        try:
            self.parallel = max(0, min(MAX_PARALLEL, int(cfg.get("museParallel", 0) or 0)))
        except (TypeError, ValueError):
            self.parallel = 0
        self.browser, self.browser_path = find_browser(cfg.get("browser") or "auto")
        self._locks: dict = {}
        self._locks_guard = threading.Lock()
        self._beats: dict = {}  # hồ sơ tài khoản → thời điểm engine đo trang lần cuối (watchdog)
        self._owners: dict = {}  # hồ sơ tài khoản → {"kind", "at"}: ai đang giữ khoá (lô / cửa sổ mở tay / kiểm phiên…)
        self._tl = threading.local()  # .key = hồ sơ tài khoản của lô đang chạy trên luồng này
        try:
            self.watchdog_sec = max(120.0, float(cfg.get("museWatchdogMin") or 0) * 60) if cfg.get("museWatchdogMin") else float(WATCHDOG_SEC)
        except (TypeError, ValueError):
            self.watchdog_sec = float(WATCHDOG_SEC)
        try:
            self.visit_tabs = max(1, min(MAX_VISIT_TABS, int(cfg.get("museVisitTabs", VISIT_TABS) or VISIT_TABS)))
        except (TypeError, ValueError):
            self.visit_tabs = VISIT_TABS
        try:  # số lần nhắc "retry now" khi agent dừng mà không có video (hỏi lại / công cụ lỗi) — config.json → museRetries
            self.retries = max(1, min(5, int(cfg.get("museRetries", 3) or 3)))
        except (TypeError, ValueError):
            self.retries = 3
        self.refresh_note()

    # ------------------------------------------------------------ xem trực tiếp (ảnh chụp tab đang chạy lô)

    def refresh_note(self) -> None:
        hidden = "chạy ẩn (cửa sổ ngoài màn hình)" if self.hidden_mode == "offscreen" else "trình duyệt ẩn"
        self.note = f"Muse · {BROWSER_LABEL[self.browser]} · " + (hidden if self.headless else "trình duyệt hiện")

    # ------------------------------------------------------------ hồ sơ / trình duyệt
    def _lock_for(self, account: dict) -> threading.Lock:
        key = self._profile(account)
        with self._locks_guard:
            if key not in self._locks:
                self._locks[key] = threading.Lock()
            return self._locks[key]

    def _profile(self, account: dict) -> str:
        email = str(account.get("email") or "")
        key = media.slug(email if "@" in email else (account.get("id") or email or "default"), 40)
        sub = "muse" if self.browser == "chromium" else "muse-" + self.browser
        return os.path.join(profiles_dir(), sub, key)

    def _launch(self, p, account: dict, headless: bool, passive: bool = False):
        """Chạy ẩn → cửa sổ Chrome ngoài màn hình (cả khi chỉ kiểm phiên, passive: antidetect-audit F4, Chrome headless có chữ
        "HeadlessChrome" trong user agent); hiddenMode=headless mới dùng Chrome không cửa sổ."""
        prof = self._profile(account)
        os.makedirs(prof, exist_ok=True)
        offscreen = bool(headless) and self.hidden_mode == "offscreen"
        identity = chrome_identity(account)
        args = ["--disable-blink-features=AutomationControlled", "--no-default-browser-check", "--mute-audio", *identity["args"]]
        if offscreen:
            args += _d.OFFSCREEN_ARGS
        elif not headless:
            # cửa sổ HIỆN (Mở trình duyệt / đăng nhập tay): hồ sơ Chrome nhớ vị trí -16000,-16000 của lần chạy ẩn → mở lại chỉ lòi
            # một cạnh ở góc màn hình (21/10) → ép vị trí + cỡ trong màn hình
            args += ["--window-position=60,40", "--window-size=1320,980"]
        kwargs = dict(
            user_data_dir=prof,
            headless=bool(headless) and not offscreen,
            accept_downloads=True,
            viewport={"width": 1280, "height": 900},
            args=args,
            ignore_default_args=["--enable-automation"],  # antidetect-audit F4: Playwright thêm cờ này cho mọi Chrome
        )
        if identity["timezone_id"]:
            kwargs["timezone_id"] = identity["timezone_id"]
        if self.browser_path:
            kwargs["executable_path"] = self.browser_path
        proxy = account.get("proxy") or {}
        if proxy.get("host"):
            scheme = "socks5" if str(proxy.get("scheme", "http")).startswith("socks") else "http"
            kwargs["proxy"] = {"server": f"{scheme}://{proxy['host']}:{proxy['port']}"}
            if proxy.get("user"):
                kwargs["proxy"].update({"username": proxy["user"], "password": proxy.get("pass") or ""})
        if proxy.get("host"):
            _d._webrtc_guard(prof)  # tool-muse: WebRTC không đi đường ngoài proxy (lộ IP máy chủ)
        ctx = p.chromium.launch_persistent_context(**kwargs)
        ctx._ssp_profile = prof
        self._load_cookies(ctx, account)
        return ctx

    def _load_cookies(self, ctx, account: dict, force: bool = False) -> bool:
        cookies = parse_cookies(account.get("cookies") or "")
        if not cookies:
            return False
        marker = os.path.join(getattr(ctx, "_ssp_profile", "") or self._profile(account), ".ssp-cookies.sha1")
        digest = hashlib.sha1(json.dumps(cookies, sort_keys=True).encode("utf-8")).hexdigest()
        try:
            with open(marker, encoding="utf-8") as fh:
                old = fh.read().strip()
        except OSError:
            old = ""
        if old == digest and not force:
            return False
        try:
            ctx.clear_cookies(domain=re.compile(r"(muse\.ai|meta\.com|facebook\.com)$"))
            ctx.add_cookies(cookies)
            with open(marker, "w", encoding="utf-8") as fh:
                fh.write(digest)
            _dbg("muse: đã nạp", len(cookies), "cookie")
            return True
        except Exception as e:  # noqa: BLE001
            _dbg("muse: nạp cookie lỗi:", e)
            return False

    @staticmethod
    def _session(ctx) -> str:
        """Hỏi /api/session từ một tab Chrome trên muse.ai (antidetect-audit F4: không bằng ctx.request, vốn đi bằng TLS của Node và
        không có client hint của Chrome) → "in" | "out" | "" (không rõ)."""
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        if not str(page.url or "").startswith(HOME_URL):
            page.goto(HOME_URL, wait_until="domcontentloaded", timeout=60000)
        status = int(page.evaluate(SESSION_JS, SESSION_URL) or 0)
        if status == 200:
            return "in"
        if status in (401, 403):
            return "out"
        return ""

    def _own(self, key: str, kind: str, tl: bool = True):
        """Ghi nhận vừa lấy khoá hồ sơ `key` để làm việc `kind` → thẻ chủ khoá. tl=True: luồng này làm việc đó (_state() trên luồng
        này sẽ beat, _disown() không cần thẻ); tl=False: việc chạy ở luồng khác (Mở trình duyệt) → truyền thẻ cho _disown."""
        tok = object()
        self._owners[key] = {"kind": kind, "at": time.time(), "tok": tok}
        self._beats[key] = time.time()
        if tl:
            self._tl.key, self._tl.tok = key, tok
        return tok

    def _disown(self, key: str, tok=None) -> None:
        """Xoá chủ khoá CHỈ KHI vẫn là của mình (thẻ khớp): luồng cũ kẹt bị lấy khoá, lúc thoát không xoá chủ khoá của lô mới."""
        tok = tok if tok is not None else getattr(self._tl, "tok", None)
        own = self._owners.get(key)
        if own is not None and own.get("tok") is tok:
            self._owners.pop(key, None)
            self._beats.pop(key, None)
        if getattr(self._tl, "key", "") == key:
            self._tl.key, self._tl.tok = "", None

    def _wait_lock(self, account: dict, tasks: list, cancels: dict, progress):
        """Chờ khoá hồ sơ tài khoản cho lô. Chờ quá STEAL_AFTER_SEC mà chủ khoá không hoạt động (không có nhịp sống quá watchdog_sec,
        hoặc không còn Chrome của hồ sơ) → đóng Chrome, THAY khoá mới và lấy (luồng cũ kẹt chỉ nhả khoá cũ, vô hại). Cửa sổ Mở trình
        duyệt đang mở thì không lấy — báo người dùng đóng cửa sổ. 28/10: 75 video chờ khoá #16 hơn 1 giờ vì luồng cũ kẹt sau khi Chrome
        đã đóng."""
        key = self._profile(account)
        waited = 0
        while True:
            lock = self._lock_for(account)  # mỗi vòng lấy khoá HIỆN TẠI: lô khác vừa thay khoá → mọi lô đang chờ chuyển sang khoá mới
            if lock.acquire(timeout=1.0):
                return lock
            waited += 1
            if all(cancels[t["id"]].is_set() for t in tasks):
                raise Cancelled()
            own = self._owners.get(key) or {}
            kind = str(own.get("kind") or "")
            note = (
                "Cửa sổ Muse của tài khoản đang mở (Mở trình duyệt) — đóng cửa sổ đó để lô chạy"
                if kind == "open_browser"
                else "Chờ trình duyệt của tài khoản rảnh" + (f" ({OWNER_LABEL.get(kind, kind)})" if kind else "")
            )
            for t in tasks:
                progress(t["id"], 1, note)
            if waited >= STEAL_AFTER_SEC and waited % 30 == 0:
                now = time.time()
                beat = max(float(self._beats.get(key) or 0), float(own.get("at") or 0))
                alive = _profile_alive(key)
                stale = (kind not in ("open_browser", "") and now - beat > self.watchdog_sec) or (not alive and now - beat > 120)
                if stale:
                    _dbg(
                        "muse: khoá tài khoản bị giữ bởi",
                        kind or "?",
                        "không hoạt động",
                        waited // 60,
                        "phút (Chrome còn:",
                        alive,
                        ") → đóng Chrome, lấy lại khoá:",
                        key,
                    )
                    _kill_profile_browser(key)
                    with self._locks_guard:
                        if self._locks.get(key) is lock:  # chưa lô nào thay trước
                            self._locks[key] = threading.Lock()
                    self._owners.pop(key, None)
                    self._beats.pop(key, None)

    def _beat(self) -> None:
        """Nhịp sống của lô trên luồng hiện tại (khoá = hồ sơ tài khoản) — luồng canh (watchdog) đọc để biết engine còn chạy."""
        key = getattr(self._tl, "key", "")
        if key:
            self._beats[key] = time.time()

    def _state(self, page, marker: str = "") -> dict:
        try:
            st = page.evaluate(STATE_JS, marker)
        except Exception as e:
            if _closed_err(e):
                raise
            if _d._nav_err(e):
                page.wait_for_timeout(1500)
                st = page.evaluate(STATE_JS, marker)
            else:
                raise
        self._beat()
        return st or {}

    def _open(self, p, account: dict, headless=None, wait_ms: int = 60000):
        """Mở hồ sơ tài khoản, vào muse.ai, chờ ô soạn tin → (ctx, page). Chưa đăng nhập → LoggedOut."""
        ctx = self._launch(p, account, self.headless if headless is None else headless)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        try:
            page.goto(HOME_URL, wait_until="domcontentloaded", timeout=60000)
        except Exception as e:
            if _closed_err(e):
                raise
            ctx.close()
            px = (account.get("proxy") or {}).get("host")
            reason = str(e).splitlines()[0].replace("Page.goto: ", "")[:90]
            raise RuntimeError(f"Không mở được muse.ai ({reason}) — kiểm tra mạng" + (f" hoặc proxy {px} của tài khoản." if px else ".")) from None
        st = self._wait_page(page, wait_ms)
        if st.get("login") and not st.get("hasComposer") and self._load_cookies(ctx, account, force=True):
            _dbg("muse: trang báo chưa đăng nhập → nạp lại cookie, tải lại")
            page.reload(wait_until="domcontentloaded", timeout=60000)
            st = self._wait_page(page, wait_ms)
        if not st.get("hasComposer") and on_auth(page.url):
            ctx.close()
            raise Checkpoint(CHECKPOINT_TEXT)
        if st.get("login") and not st.get("hasComposer"):
            ctx.close()
            raise LoggedOut("Tài khoản chưa đăng nhập trên muse.ai (DIE) — phiên đã hết hạn, dán cookie mới cho tài khoản này.")
        if not st.get("hasComposer"):
            ctx.close()
            raise RuntimeError("Không thấy ô soạn tin trên muse.ai — trang chưa tải xong (mạng / proxy chậm) hoặc đã đổi giao diện (xem COMPOSER).")
        return ctx, page

    def _fresh_thread(self, page, on_progress=None) -> bool:
        """Mở side chat mới (hội thoại trống) trong tab này cho task sắp gửi → True nếu mở được; lỗi → ở lại hội thoại hiện tại."""
        if not self.side_chat:
            return False
        try:
            page.goto(THREAD_NEW_URL, wait_until="domcontentloaded", timeout=60000)
            st = self._wait_page(page, 45000)
            if st.get("hasComposer") and not st.get("login"):
                return True
            if on_auth(page.url):
                raise Checkpoint(CHECKPOINT_TEXT)
            _dbg("muse: thread/new không hiện ô soạn → dùng hội thoại hiện tại")
        except Checkpoint:
            raise
        except Exception as e:
            if _closed_err(e):
                raise
            _dbg("muse: mở side chat mới lỗi:", str(e)[:120])
        try:
            page.goto(HOME_URL, wait_until="domcontentloaded", timeout=60000)
            self._wait_page(page, 45000)
        except Exception as e:
            if _closed_err(e):
                raise
        return False

    def _new_tab(self, ctx):
        """Tab phụ (gửi tin / thăm lại thread): mở trang chủ để có phiên sẵn, chưa vào thread nào."""
        page = ctx.new_page()
        try:
            page.goto(HOME_URL, wait_until="domcontentloaded", timeout=60000)
            st = self._wait_page(page, 45000)
            if not st.get("hasComposer") and on_auth(page.url):
                raise Checkpoint(CHECKPOINT_TEXT)
            if st.get("login") and not st.get("hasComposer"):
                raise LoggedOut("Muse đã đăng xuất tài khoản này giữa chừng (DIE) — dán cookie mới cho tài khoản này.")
            return page
        except Exception:
            try:
                page.close()
            except Exception:  # noqa: BLE001
                pass
            raise

    def _wait_page(self, page, wait_ms: int) -> dict:
        t0 = time.time()
        st: dict = {}
        auth_since = 0.0
        while time.time() - t0 < wait_ms / 1000:
            try:
                st = self._state(page)
            except Exception as e:
                if _closed_err(e):
                    raise
                st = {}
            if st.get("hasComposer") or st.get("login"):
                break
            if on_auth(page.url):  # D37: Meta giữ tài khoản → không chờ ô soạn tin cho hết giờ
                auth_since = auth_since or time.time()
                if time.time() - auth_since >= AUTH_SETTLE_SEC:
                    break
            else:
                auth_since = 0.0
            page.wait_for_timeout(1000)
        if st.get("hasComposer"):
            page.wait_for_timeout(1500)  # trang vẽ nốt bảng trạng thái / lịch sử
        return st

    # ------------------------------------------------------------ gửi tin / chờ kết quả
    def _approve(self, page, st: dict, on_progress=None) -> bool:
        """Hộp "Allow Muse to access …?" → bấm theo cấu hình. → True nếu đã bấm."""
        ap = st.get("approval")
        if not ap:
            return False
        if self.approve == "deny":
            raise RotateAccount(
                f'Muse xin phép dùng công cụ ngoài ({ap.get("text", "")[:80]}) — config.json → museApprove đang là "deny" '
                'nên tool không tự duyệt; mở cửa sổ Muse của tài khoản để tự bấm Allow, hoặc đặt museApprove: "always".'
            )
        want = [APPROVE_ALWAYS, APPROVE_ONCE] if self.approve == "always" else [APPROVE_ONCE, APPROVE_ALWAYS]
        labels = ap.get("buttons") or []
        for lab in want:
            if lab in labels:
                try:
                    page.get_by_role("button", name=lab, exact=True).first.click(timeout=5000)
                    _dbg("muse: đã bấm", lab, "—", ap.get("text", "")[:100])
                    if on_progress:
                        on_progress(None, f"Đã duyệt yêu cầu của Muse ({lab})")
                    page.wait_for_timeout(4000)  # hộp xin phép biến mất hơi chậm (đo 20/10: 1,5 giây vẫn thấy → bấm lần hai)
                    return True
                except Exception as e:  # noqa: BLE001
                    _dbg("muse: bấm", lab, "lỗi:", e)
        return False

    def _wait_idle(self, page, cancel, timeout: float, on_progress=None) -> dict:
        """Chờ agent hết bận trong tab này (lượt trước còn chạy) — kể cả duyệt hộp xin phép còn treo."""
        t0 = time.time()
        st = self._state(page)
        while (st.get("busy") or st.get("approval")) and time.time() - t0 < timeout:
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            if st.get("approval"):
                self._approve(page, st, on_progress)
            page.wait_for_timeout(3000)
            st = self._state(page)
        return st

    def _attach(self, page, files: list, on_progress) -> None:
        if not files:
            return
        on_progress(4, f"Đang tải {len(files)} ảnh lên")
        inp = page.locator(FILE_INPUT)
        if inp.count():
            inp.first.set_input_files(files)
        else:
            with page.expect_file_chooser(timeout=10000) as fc:
                page.get_by_role("button", name="Attach file").first.click(timeout=5000)
            fc.value.set_files(files)
        t0 = time.time()
        while time.time() - t0 < 180:
            st = self._state(page)
            if st.get("attach", 0) >= len(files):
                page.wait_for_timeout(1500)
                return
            page.wait_for_timeout(1000)
        raise RuntimeError(f"Đính kèm {len(files)} ảnh vào ô soạn Muse quá 3 phút chưa xong — mạng chậm hoặc Muse không nhận tệp.")

    def _send(self, page, text: str, marker: str) -> None:
        box = page.locator(COMPOSER).first
        box.click(timeout=10000)
        box.fill(text)
        page.wait_for_timeout(300)
        box.press("Enter")
        for attempt in range(2):
            t0 = time.time()
            while time.time() - t0 < 15:
                st = self._state(page, marker)
                if st.get("userIdx", -1) >= 0 or st.get("busy"):
                    return
                page.wait_for_timeout(1000)
            if attempt == 0:  # Enter không gửi (ô còn chữ) → bấm nút Send
                try:
                    page.locator(SEND_BTN).first.click(timeout=3000)
                except Exception:  # noqa: BLE001
                    box.press("Enter")
        raise RuntimeError("Gửi tin cho Muse không thành — tin không hiện trong hội thoại sau 30 giây.")

    def _stop(self, page) -> None:
        try:
            if page.locator(STOP_BTN).count():
                page.locator(STOP_BTN).first.click(timeout=3000)
        except Exception:  # noqa: BLE001
            pass

    # ------------------------------------------------------------ tải về
    def _blob_to_file(self, page, src: str, path: str) -> str:
        info = page.evaluate(BLOB_LOAD_JS, src)
        size = int((info or {}).get("size") or 0)
        if size < 1000:
            raise RuntimeError(f"blob quá nhỏ ({size} byte)")
        try:
            with open(path, "wb") as fh:
                for start in range(0, size, BLOB_CHUNK):
                    fh.write(base64.b64decode(page.evaluate(BLOB_CHUNK_JS, [start, BLOB_CHUNK])))
                    self._beat()
        finally:
            try:
                page.evaluate(BLOB_FREE_JS)
            except Exception:  # noqa: BLE001
                pass
        return str((info or {}).get("type") or "")

    def _download_video(self, page, card: dict, path: str, on_progress) -> None:
        on_progress(90, "Đang tải về")
        try:
            with page.expect_download(timeout=90000) as dl:
                r = page.evaluate(CLICK_DOWNLOAD_JS, card.get("src") or "")
                if r != "ok":
                    raise RuntimeError(f"không thấy nút Download video ({r})")
            dl.value.save_as(path)  # không có thời hạn — tải kẹt thì watchdog đóng Chrome → văng lỗi → đọc blob / lô kết thúc
            self._beat()
            if os.path.getsize(path) < 10_000:
                raise RuntimeError("tệp tải về quá nhỏ")
            return
        except Exception as e:  # noqa: BLE001
            _dbg("muse: tải qua nút Download lỗi → đọc blob trong trang:", str(e)[:120])
        self._blob_to_file(page, card["src"], path)

    # ------------------------------------------------------------ câu lệnh
    @staticmethod
    def _ref_list(task: dict, names: list) -> str:
        """ "Image k = <tên>[: <mô tả chi tiết>]" cho từng ảnh — refs.notes[k] (tệp .txt cạnh ảnh / refs.txt / ô Chi tiết) đi kèm tên."""
        refs = task.get("refs") or {}
        notes = refs.get("notes") if isinstance(refs.get("notes"), list) else []
        out = []
        for k, n in enumerate(names, 1):
            s = f"Image {k} = {(n or '').lstrip('@') or 'reference ' + str(k)}"
            d = re.sub(r"\s+", " ", str(notes[k - 1] or "")).strip() if k - 1 < len(notes) else ""
            if d:
                s += f": {d}"
            out.append(s)
        return "; ".join(out)

    def _ref_plan(self, task: dict) -> tuple:
        """Ảnh tham chiếu của task → (nguồn ảnh, tên từng ảnh, ghi chú chế độ) — chưa ghi tệp. Nối dài: nguồn = "" (ffmpeg lấy sau)."""
        refs = task.get("refs") or {}
        imgs = refs.get("images") if isinstance(refs.get("images"), list) else ([refs.get("image")] if refs.get("image") else [])
        srcs = [x for x in imgs if x][:MAX_REF_IMAGES]
        nm = refs.get("names") if isinstance(refs.get("names"), list) else []
        names = [str(nm[i] if i < len(nm) and nm[i] else "") for i in range(len(srcs))]
        note = ""
        if srcs:
            note = REFS_NOTE.format(list=self._ref_list(task, names), rules=self.rules)
        return srcs, names, note

    def _ref_names(self, task: dict) -> tuple:
        """(tên từng ảnh, ghi chú) — để dựng lại đúng câu lệnh đã gửi (tìm tin của task trong hội thoại) mà không cần tệp."""
        _srcs, names, note = self._ref_plan(task)
        return names, note

    def _markers(self, task: dict) -> list:
        """Dấu tin của task trong thread (xem _markers_of); việc lấy lại video (D41 T5) dùng dấu chung "Video brief:"."""
        if task.get("anyBrief"):  # D41 T5: việc lấy lại video — mọi câu lệnh video đều có "Video brief:", lời nhắc thì không
            return [BRIEF_MARK]
        return self._markers_of(task)

    def _markers_of(self, task: dict) -> list:
        """Dấu tin của task trong thread: mẫu hiện tại trước, rồi mẫu cũ (task gửi trước 2.2.9 chưa có REFERENCE FIDELITY / mô tả
        ảnh) → Lấy lại video / Kiểm tra tiến trình vẫn tìm được tin trong thread đã gửi bằng bản cũ."""
        names, note = self._ref_names(task)
        text = self._compose(task, names, note)
        out = [self._brief_marker(text)]
        if out[0] != self._marker(text):  # mẫu tuỳ chỉnh không có "Video brief:" → thêm cả tin (và bản ghi chú cũ) như trước 2.2.15
            return out
        if note:
            legacy = REFS_NOTE_LEGACY.format(
                list="; ".join(f"Image {k} = {(n or '').lstrip('@') or 'reference ' + str(k)}" for k, n in enumerate(names, 1))
            )
            m2 = self._marker(self._compose(task, names, legacy))
            if m2 not in out:
                out.append(m2)
        return out

    def _find_msg(self, page, task: dict) -> tuple:
        """Thẻ video của task trong thread vừa mở → (thẻ đã nạp, state, còn thẻ đang nạp?, dấu tin đã khớp) — thử lần lượt các dấu tin."""
        cards, st, pending, marker = [], {}, False, ""
        for i, marker in enumerate(self._markers(task)):
            cards, st, pending = self._cards_of(page, marker, 20 if i == 0 else 3, want=_want(task))
            if st.get("userIdx", -1) >= 0:
                break
        return cards, st, pending, marker

    def _ref_files(self, task: dict, tmpdir: str, settings: dict) -> tuple:
        """Ảnh tham chiếu của task → (danh sách tệp, tên từng ảnh, ghi chú chế độ)."""
        srcs, names, note = self._ref_plan(task)
        sub = os.path.join(tmpdir, media.slug(str(task.get("id") or "t"), 24))
        os.makedirs(sub, exist_ok=True)
        files = [_d._materialize(src, sub, i + 1) for i, src in enumerate([s for s in srcs if s])]
        return files, names, note

    def _compose(self, task: dict, names: list, note: str) -> str:
        prompt = str(task.get("prompt") or "").strip()
        for k, nm in enumerate(names, 1):  # "@CHAR_HANNAH_SHEET" trong câu lệnh → "Image 1" đúng số ảnh đính kèm
            nm = str(nm or "").lstrip("@")
            if nm:
                prompt = re.sub(r"@" + re.escape(nm) + r"\b", f"Image {k}", prompt)
        ratio = str(task.get("ratio") or "9:16")
        if _want(task) == "image":  # mẫu video tuỳ chỉnh (museTemplate) không áp cho ảnh
            return IMAGE_TEMPLATE.format(count=1, s="", ratio=ratio, orient=ORIENT.get(ratio, ""), images=note, prompt=prompt)
        dur = int(task.get("duration") or 10)
        tpl = self.template or VIDEO_TEMPLATE
        return tpl.format(dur=dur, ratio=ratio, orient=ORIENT.get(ratio, ""), images=note, prompt=prompt)

    @classmethod
    def _brief_marker(cls, text: str) -> str:
        """Dấu nhận tin của task = phần "Video brief: <câu lệnh>" của tin đã gửi (duy nhất theo task trong thread của nó; không phụ thuộc
        mẫu câu lệnh / quy tắc đổi giữa các bản → Lấy lại video / Kiểm tra tiến trình vẫn tìm được tin gửi bằng bản cũ). Mẫu tuỳ chỉnh
        không có "Video brief:" → cả tin như trước."""
        i = text.find("Video brief:")
        if i < 0:
            i = text.find("Image brief:")
        return cls._marker(text[i:] if i >= 0 else text)

    @staticmethod
    def _marker(text: str) -> str:
        """Dấu nhận tin của task trong hội thoại = toàn bộ câu lệnh đã gửi, gộp khoảng trắng (STATE_JS so khớp cùng cách).
        Đo 20/10: lấy 60 ký tự đầu thì mọi task cùng thời lượng / khổ đều khớp nhau → recover lấy nhầm video thread khác."""
        return re.sub(r"\s+", " ", str(text or "")).strip()[:4000]

    # ------------------------------------------------------------ video
    def submit(self, task, account, settings, on_progress, cancel):
        res: dict = {}

        def done(_tid, r):
            res.update(r)

        err: list = []

        def error(_tid, msg, kind=None, meta=None):
            err.append((msg, kind))

        self.submit_batch([task], account, settings, lambda _t, p, s=None, m=None: on_progress(p, s, m), done, error, {task["id"]: cancel})
        if res:
            return res
        msg, kind = err[0] if err else ("Không có kết quả.", None)
        if kind == "quota":
            raise QuotaExceeded(msg)
        if kind == "refusal":
            raise Refused(msg)
        e = RuntimeError(msg)
        if kind:
            e.kind = kind  # type: ignore[attr-defined]
        raise e

    def submit_batch(self, tasks, account, settings, progress, done, error, cancels):
        """Một trình duyệt, MỘT tab cho cả lô. GỬI HẾT trước: mỗi task một side chat mới (đính kèm ảnh + câu lệnh), gửi xong rời
        thread (không giữ tab) — tới `museParallel` video đang chờ cùng lúc (0 = cả lô); rồi tab đó đi thăm lại lần lượt từng thread:
        duyệt yêu cầu, nhận thẻ video, tải về. Tắt side chat → gửi lần lượt từng câu vào hội thoại chính."""
        tasks = [t for t in tasks if not cancels[t["id"]].is_set()]
        for t in tasks:  # Tạo lại trong thread cũ (giao diện gửi retryConv) — chỉ khi thread thuộc đúng tài khoản chạy lô này
            rc = t.get("retryConv") if isinstance(t.get("retryConv"), dict) else {}
            t["_retry"] = rc.get("conv") if rc.get("conv") and rc.get("accountId") == account.get("id") else ""
        if not tasks:
            return
        max_wait = max(60.0, float(settings.get("maxWaitMin") or 20) * 60)
        poll = max(1.0, float(settings.get("pollMs") or 3000) / 1000)
        parallel = self._limit(len(tasks))
        lock = self._wait_lock(account, tasks, cancels, progress)
        live_key = self._profile(account)
        self._own(live_key, "batch")
        _dbg("muse: lô", len(tasks), "video trên", account.get("name"), "— gửi cùng lúc", parallel, "· tab dò", self.visit_tabs)
        stop = threading.Event()

        def watchdog():
            """Engine không đo được trang quá watchdog_sec (lệnh Playwright kẹt: save_as, evaluate, goto…) → đóng Chrome của hồ sơ này."""
            while not stop.wait(15):
                last = self._beats.get(live_key) or 0
                if last and time.time() - last > self.watchdog_sec:
                    self._beats[live_key] = time.time()
                    _dbg("muse: watchdog — engine đứng im", int((time.time() - last) // 60), "phút → đóng Chrome của", live_key)
                    _kill_profile_browser(live_key)

        threading.Thread(target=watchdog, name="muse-watchdog", daemon=True).start()
        try:
            with sync_playwright() as p, tempfile.TemporaryDirectory(prefix="ssp-muse-") as tmpdir:
                for i, t in enumerate(tasks):
                    progress(t["id"], 2, "Đang mở Muse" if i < parallel else "Chờ lượt trong lô")
                ctx, home = self._open(p, account)
                try:
                    self._run_jobs(ctx, home, tasks, settings, progress, done, error, cancels, tmpdir, max_wait, poll, parallel, live_key)
                finally:
                    try:
                        ctx.close()
                    except Exception:  # noqa: BLE001
                        pass
        finally:
            stop.set()
            self._disown(live_key)
            _dbg("muse: lô kết thúc trên", account.get("name"))
            try:
                lock.release()
            except RuntimeError:
                pass  # khoá đã bị lô khác lấy lại (luồng này từng kẹt)

    def _limit(self, n: int) -> int:
        """Số video gửi cùng lúc trên một tài khoản: museParallel (0 = cả lô n); không side chat → 1. Đọc lại mỗi vòng gửi."""
        return (self.parallel if self.parallel > 0 else max(1, n)) if self.side_chat else 1

    def _run_jobs(self, ctx, home, tasks, settings, progress, done, error, cancels, tmpdir, max_wait, poll, limit, live_key: str = "") -> None:
        """Gửi hết (tới `limit` video đang chờ) rồi thăm lại — MỘT tab cho cả tài khoản: gửi từng câu (mỗi câu một side chat),
        xen kẽ mở URL từng thread đã gửi — bận thì rời đi ngay, có thẻ thì tải, agent dừng mà không có thẻ thì gửi lại brief
        một lần. Thread không giữ tab nên 80 video đang chờ vẫn chỉ một tab (một kết nối tới máy ảo Muse)."""
        pending = list(tasks)
        inflight: list = []
        many = limit > 1 and self.side_chat

        def fail_rest(msg: str, kind: str) -> None:
            for t in pending:
                if not cancels[t["id"]].is_set():
                    error(t["id"], msg, kind)
            pending.clear()

        def handle(e, tid: str) -> bool:
            """Lỗi của một job → báo task; → True nếu phải dừng cả lô (trình duyệt đóng)."""
            if isinstance(e, Cancelled):
                return False
            if isinstance(e, QuotaExceeded):
                error(tid, str(e), "quota")
                fail_rest(str(e), "quota")
                return False
            if isinstance(e, LoggedOut):
                error(tid, str(e), "logout")
                fail_rest(str(e), "logout")
                return False
            if _closed_err(e):
                msg = "Cửa sổ Muse của tài khoản bị đóng giữa chừng — bấm Tạo lại."
                # task đã gửi (có thread): video có thể vẫn đang tạo / đã xong trong thread → giao diện dò lại, KHÔNG gửi lại
                for job in list(inflight):
                    if job.conv:
                        error(
                            job.task["id"],
                            "Trình duyệt Muse không phản hồi / bị đóng giữa chừng — tool dò lại thread đã gửi của video này.",
                            "recheck",
                        )
                    else:
                        error(job.task["id"], msg, "requeue")
                inflight.clear()
                error(tid, msg, "requeue")  # đã báo ở trên thì api bỏ qua lần này
                fail_rest(msg, "requeue")
                return True
            error(tid, str(e) or e.__class__.__name__, getattr(e, "kind", None))
            return False

        def release(tab) -> None:
            if tab["job"] is not None:
                tab["job"].visiting = False
                tab["job"].checked_at = time.time()
            tab["job"] = None

        tabs = [{"page": home, "job": None, "nav": 0.0}]
        extra: list = []

        def fresh_page(tab, why: str = "") -> None:
            """Thay trang của tab bằng trang MỚI (đóng trang cũ, không chạy beforeunload) trước mỗi lần mở thread / gửi câu. 28/10: goto
            từ trang thread này sang thread khác treo đủ 60 giây gần như mỗi lần (trang cũ giữ video / chặn rời trang), tab dò thêm
            "Page crashed" → lô 150 video chỉ ra ~1 video / 3 phút. Trang mới không có gì chặn, bộ nhớ trang cũ được giải phóng."""
            old = tab["page"]
            pg = ctx.new_page()
            extra.append(pg)
            tab["page"], tab["nav"] = pg, 0.0
            try:
                old.close(run_before_unload=False)
            except Exception:  # noqa: BLE001
                pass
            if old in extra:
                extra.remove(old)
            if why:
                _dbg("muse: thay tab mới —", why)

        want = max(0, self.visit_tabs - 1) if many else 0
        if want:  # 28/10: 2 tài khoản × 6 tab muse.ai trên máy còn ~2 GB RAM trống → "Page crashed", trang treo, lô chậm
            batches = max(1, sum(1 for o in list(self._owners.values()) if o.get("kind") == "batch"))
            avail = _avail_mb()
            room = max(0, int((avail - RAM_RESERVE_MB) / TAB_MB / batches))
            if room < want:
                _dbg("muse: RAM trống", avail, "MB ·", batches, "lô Muse đang chạy →", room, "tab dò thêm thay vì", want)
                want = room
        if many:  # tab dò thêm: trang trắng, mỗi lần ghé mở trang mới vào thẳng thread → dò song song
            for _ in range(want):
                try:
                    pg = ctx.new_page()
                except Exception as e:
                    if _closed_err(e) and not _crash_err(e):
                        raise
                    _dbg("muse: mở tab dò thêm lỗi:", str(e)[:100])
                    continue
                extra.append(pg)
                tabs.append({"page": pg, "job": None, "nav": 0.0})
        try:
            while pending or inflight:
                self._beat()
                # Cài đặt → Meta Muse: số video gửi cùng lúc đọc lại MỖI VÒNG → đổi giữa lô có tác dụng ngay (21/10: lô 80 video bắt đầu
                # với 2, chỉnh lên 8 mà vẫn "2 video đang chờ" vì `limit` chỉ tính lúc bắt đầu lô)
                limit = self._limit(len(tasks))
                many = limit > 1 and self.side_chat
                # huỷ từ giao diện
                for job in list(inflight):
                    if job.cancel is not None and job.cancel.is_set():
                        inflight.remove(job)
                        for tab in tabs:
                            if tab["job"] is job:
                                self._stop(tab["page"])
                                release(tab)
                pending = [t for t in pending if not cancels[t["id"]].is_set()]
                # 1) gửi thêm MỘT câu mỗi vòng (gửi mất 5–20 giây; xen kẽ với thăm thread cho video đã gửi về sớm);
                #    tab đang đứng chờ ở một thread (thẻ đang nạp…) thì chưa gửi
                if pending and len(inflight) < limit and not (not many and inflight) and tabs[0]["job"] is None:
                    t = pending.pop(0)
                    tid = t["id"]
                    prog = lambda pct, stage=None, meta=None, tid=tid: progress(tid, pct if pct is not None else 10, stage, meta)
                    try:
                        if self.side_chat:
                            fresh_page(tabs[0])
                        job = self._begin(tabs[0]["page"], t, settings, prog, cancels[tid], tmpdir, max_wait)
                        inflight.append(job)
                        progress(tid, 10, f"Đã gửi — chờ Muse ({len(inflight)} việc đang chờ)")
                    except Exception as e:  # noqa: BLE001
                        if _crash_err(e) and not isinstance(e, (LoggedOut, QuotaExceeded)):
                            _dbg("muse: tab gửi crash → gửi lại câu này sau:", str(e)[:80])
                            pending.insert(0, t)
                            fresh_page(tabs[0], "tab gửi crash")
                            continue
                        if handle(e, tid):
                            return
                    continue
                # 2) thăm thread: mỗi tab một thread, đo một lần rồi quyết định ở lại / rời đi
                acted = False
                for tab in list(tabs):
                    if tab["job"] is None:
                        job = self._pick_visit(inflight)
                        if job is None:
                            continue
                        tab["job"], job.visiting = job, True
                        try:
                            fresh_page(tab)
                            tab["nav"] = time.time()
                            tab["page"].goto(job.conv or HOME_URL, wait_until="commit", timeout=30000)  # _visit tự chờ trang vẽ xong
                        except Exception as e:
                            if _closed_err(e) and not _crash_err(e):
                                raise
                            _dbg("muse: mở lại thread lỗi:", str(e)[:100])
                            release(tab)
                        acted = True
                        continue
                    job = tab["job"]
                    tid = job.task["id"]
                    try:
                        r = self._visit(tab, job, settings)
                    except Exception as e:  # noqa: BLE001
                        if _crash_err(e):  # trang thread crash (thường do thiếu RAM) → bỏ bớt một tab dò, thăm lại sau (không bỏ cả lô)
                            release(tab)
                            if tab is not tabs[0] and len(tabs) > 1:
                                tabs.remove(tab)
                                try:
                                    tab["page"].close(run_before_unload=False)
                                except Exception:  # noqa: BLE001
                                    pass
                                _dbg("muse: trang thread crash → bỏ bớt 1 tab dò (còn", len(tabs), "tab):", str(e)[:80])
                            else:
                                _dbg("muse: trang thread crash → thay tab:", str(e)[:80])
                                fresh_page(tab)
                            acted = True
                            continue
                        if not _closed_err(e) and _d._nav_err(e) and time.time() - tab["nav"] < VISIT_MEDIA_SEC:
                            continue  # trang còn đang tải (goto commit) → đo lại vòng sau, giữ tab ở thread này
                        release(tab)
                        if handle(e, tid):  # trình duyệt đóng → handle báo cả inflight (job này còn trong danh sách)
                            return
                        if job in inflight:
                            inflight.remove(job)
                        acted = True
                        continue
                    if r == "done":
                        inflight.remove(job)
                        done(tid, job.result)
                        release(tab)
                        fresh_page(tab)  # trang thread (video vài MB + 10 MB JS) đóng ngay, không giữ tới lần ghé sau
                        acted = True
                    elif r == "released":
                        release(tab)
                        fresh_page(tab)
                        acted = True
                if not acted:
                    try:
                        tabs[0]["page"].wait_for_timeout(int(poll * 1000))
                    except Exception as e:
                        if _closed_err(e) and not _crash_err(e):
                            raise
                        time.sleep(poll)
        finally:
            for p in extra:
                try:
                    p.close()
                except Exception:  # noqa: BLE001
                    pass

    @staticmethod
    def _pick_visit(inflight: list):
        """Thread đáng thăm nhất: chưa có tab nào đang ghé, gửi được ít nhất VISIT_GAP_SEC giây, lâu chưa thăm nhất."""
        now = time.time()
        cands = [j for j in inflight if not j.visiting and now - j.sent_at >= VISIT_GAP_SEC and now - j.checked_at >= VISIT_GAP_SEC]
        return min(cands, key=lambda j: j.checked_at) if cands else None

    @staticmethod
    def _pending_cards(st: dict) -> list:
        """D41: chỉ số (trong danh sách thẻ video của trang) của các thẻ sau tin của mình chưa có src — thẻ chờ mở."""
        return [i for i, c in enumerate(st.get("videos") or []) if not c.get("src") and c.get("idx", -1) > st.get("userIdx", -1)]

    def _open_card(self, page, k: int) -> None:
        """D41: bấm mở thẻ video thứ k (thứ tự trong trang) → Muse dựng <video> blob trong thẻ (spike S2). N15: cú bấm thường hết giờ
        (Playwright chờ thẻ "ổn định / nhận chuột") → ghi lý do rồi bấm force; spike S5: force mở được thẻ, dispatch_event thì không."""
        card = page.locator(VIDEO_CARD).nth(k)
        try:
            card.scroll_into_view_if_needed(timeout=5000)
            card.click(timeout=CARD_CLICK_MS)
            return
        except Exception as e:
            if _closed_err(e):
                raise
            _dbg("muse: bấm thường thẻ video không được → bấm force:", _click_reason(e))
        card.click(force=True, timeout=CARD_FORCE_MS)

    @staticmethod
    def _close_viewer(page) -> None:
        """D41: đóng hộp xem media mà việc bấm mở thẻ mở ra."""
        try:
            page.keyboard.press("Escape")
        except Exception:  # noqa: BLE001
            pass

    def _unopened_card(self, page, job: _Job, st: dict, last: str, now: float, nav: float) -> str:
        """D41 (N12): "open" khi đang mở thẻ chờ mở (ở lại tab), "settle" khi chờ thẻ của chữ "Video duration", "reload" khi thẻ không
        mở được trên lần nạp trang này (N15: rời tab, thăm lại trên trang mới), "" khi không có thẻ chờ mở (xếp loại như trước).
        Thẻ hiện được CARD_CLICK_DELAY giây mới bấm; chưa mở thì bấm lại sau CARD_RECLICK_SEC. CARD_LOADS lần nạp vẫn không mở được
        → WaitedTooLong (runner dò lại chỉ xem): đã có thẻ là đã có video, không xếp từ chối theo chữ."""
        pending = self._pending_cards(st)
        if pending:
            if job.card_seen_nav != nav:  # thẻ hiện trên lần nạp trang này: đếm lại từ đầu
                job.card_seen_nav, job.card_wait_from, job.card_clicked_at = nav, now, 0.0
            if now - job.card_wait_from >= CARD_OPEN_SEC:
                job.card_failed_loads += 1
                _dbg(
                    "muse: thẻ video không mở được sau",
                    int(now - job.card_wait_from),
                    f"giây (lần nạp trang {job.card_failed_loads}/{CARD_LOADS}):",
                    job.conv,
                )
                if job.card_failed_loads >= CARD_LOADS:
                    raise WaitedTooLong(
                        f"Muse đã gửi thẻ {_what(job.want)} nhưng thẻ không mở được sau {CARD_LOADS} lần nạp trang — tool dò lại thread, "
                        "không gửi lại."
                    )
                return "reload"
            due = not job.card_clicked_at or now - job.card_clicked_at >= CARD_RECLICK_SEC
            if now - job.card_wait_from >= CARD_CLICK_DELAY and due:
                try:
                    self._open_card(page, pending[-1])
                except Exception as e:
                    if _closed_err(e):
                        raise
                    _dbg("muse: bấm mở thẻ video lỗi:", _click_reason(e))
                job.card_opened, job.card_clicked_at = True, time.time()  # N15: tính từ lúc bấm xong (bấm có thể mất 13 giây)
            job.on_progress(86, f"Đang mở {_what(job.want)}")
            return "open"
        if VIDEO_MARK_RE.search(last or ""):
            job.card_wait_from = job.card_wait_from or now
            if now - job.card_wait_from < CARD_SETTLE_SEC:
                job.on_progress(86, f"Đang chờ thẻ {_what(job.want)}")
                return "settle"
        return ""

    def _visit(self, tab: dict, job: _Job, settings: dict) -> str:
        """Một lần đo thread đang mở trong tab → "wait" (ở lại tab thêm), "released" (rời đi, thăm lại sau), "done" (job.result có kết quả).
        Ném LoggedOut / QuotaExceeded / Refused / RuntimeError cho job này."""
        page = tab["page"]
        now = time.time()
        since_nav = now - tab["nav"]
        # hạn chót TỔNG kể từ lúc gửi (máy ảo thức + tạo + nạp thẻ): quá hạn → thôi theo dõi trong lô, giao diện dò lại thread sau
        # (26/10: có video đợi 4 giờ trong lô mà không có mốc nào kết thúc)
        base = max(job.sent_at, job.nudged_at or 0.0)  # mốc tính hạn: lần gửi / lần nhắc gần nhất
        if now - base > job.max_wait + 2 * NOT_STARTED_SEC:
            raise _recheck_error(f"Quá {int((now - base) // 60)} phút chưa nhận được video trong lô — tool dò lại thread đã gửi, không gửi lại.")
        st = self._state(page, job.marker)
        if st.get("login") and not st.get("hasComposer"):
            raise LoggedOut("Muse đã đăng xuất tài khoản này giữa chừng (DIE) — dán cookie mới cho tài khoản này.")
        if st.get("approval"):
            job.approvals = getattr(job, "approvals", 0) + 1
            if job.approvals > APPROVE_MAX:
                raise RuntimeError("Hộp xin phép của Muse không đóng được sau nhiều lần bấm — mở cửa sổ Muse của tài khoản để tự duyệt.")
            if self._approve(page, st, job.on_progress):
                return "wait"
            return "released"  # không có nút để bấm → rời đi, thăm lại sau (trước: "wait" mãi → cả lô đứng im)
        if st.get("userIdx", -1) < 0:
            if since_nav < VISIT_MSG_SEC:
                return "wait"  # lịch sử thread tải muộn hơn ô soạn (~5 giây)
            _dbg("muse: thăm", job.conv, "— chưa thấy tin của task sau", int(since_nav), "giây")
            return "released"
        mine = [c for c in st.get(_cards_key(job.want)) or [] if c.get("src") and c.get("idx", -1) > st["userIdx"]]
        cards = mine  # 26/10: thẻ có src là tải được ngay qua nút Download (máy chủ) — không chờ blob nạp xong (dur > 0)
        loading = False
        busy = bool(st.get("busy"))
        status = str(st.get("status") or "").strip()
        reply = st.get("reply") or ""
        if busy:
            job.was_busy = True
            job.started_at = job.started_at or now
            job.idle_visits = 0
        if cards and not busy:
            try:
                job.result = self._finish(job, settings, cards, page=page)  # tải từ tab đang mở thread (không phải tab gửi)
                if job.card_opened:
                    self._close_viewer(page)
                rl_done = st.get("replyLast")
                if note := _fallback_note(reply if rl_done is None else rl_done):  # D41 (N12): video thay thế + ghi chú
                    job.result["note"] = note
                    _report_reply(job, "video thay thế", reply if rl_done is None else rl_done)
                return "done"
            except Exception as e:
                if _closed_err(e):
                    raise
                _dbg("muse: thẻ có mà chưa tải được:", str(e)[:100])
                loading = True  # nút Download / blob chưa sẵn (máy ảo chưa kết nối) → chờ thêm trong tab rồi thăm lại sau
        last = st.get("replyLast")
        last = reply if last is None else last
        if not cards and not busy and job.want != "image":
            waiting = self._unopened_card(page, job, st, last, now, tab["nav"])  # D41 (N12)
            if waiting == "open":
                return "wait"  # đã bấm mở: ở lại tab (rời đi thì trang nạp lại, thẻ lại đóng)
            if waiting == "reload":
                job.on_progress(86, f"Mở lại thread để lấy {_what(job.want)}")
                return "released"  # N15: vòng lô thăm lại trên trang mới (fresh_page + goto), như đường dò lại đã mở được thẻ
            if waiting == "settle":
                return "wait" if since_nav < VISIT_MEDIA_SEC else "released"
        if not cards and QUOTA_STRONG_RE.search(last or ""):  # tool-muse: báo hết lượt ngay, không chờ hết bận / nhắc lại
            raise QuotaExceeded("Muse báo hết lượt tạo: " + last.strip().replace("\n", " ")[:600])
        if loading or (not busy and NOT_FOUND_RE.search(reply)):
            if since_nav < VISIT_MEDIA_SEC:
                job.on_progress(86, f"Đang nạp {_what(job.want)}")
                return "wait"
            return "released"  # blob về chậm / "Video not found" (máy ảo chưa kết nối) → thăm lại sau, KHÔNG gửi lại
        if not busy and WARMING_RE.search(status):
            # máy ảo chưa kết nối với tab này → không đọc được agent bận hay không; đợi lượt sau (đo 21/10: có khi 5–20 phút)
            job.on_progress(10, "Chờ máy ảo Muse kết nối")
            if since_nav < VISIT_MSG_SEC:
                return "wait"
            return "released"
        if busy or cards:
            elapsed = now - (job.started_at or job.sent_at)
            if job.started_at and elapsed > job.max_wait:
                self._stop(page)
                raise WaitedTooLong(f"Quá {int(job.max_wait // 60)} phút Muse chưa trả {_what(job.want)}.")
            job.on_progress(
                10 + 75 * min(1.0, elapsed / max(30.0, job.expect_sec)),
                "Đang render" + (f" · {status}" if status and not re.search(r"^connected$|^muse$", status, re.I) else ""),
            )
            return "released"
        # agent không bận, chưa có thẻ: thẻ hiện ~20 giây sau chữ trả lời → ở lại tab thêm trước khi tính là "im"
        if since_nav < IDLE_SETTLE_SEC:
            return "wait"
        rl = st.get("replyLast")
        rl = _nfc(reply if rl is None else rl)  # trả lời SAU tin nhắn cuối của mình — câu lỗi cũ trước lời nhắc không tính lại
        kind = reply_kind(rl)  # tool-muse: một chỗ phân loại; câu "try again later" đi cùng lỗi 502 vẫn là lỗi máy chủ
        toolfail = kind == "toolfail"
        if kind == "quota":
            raise QuotaExceeded("Muse báo hết lượt tạo: " + rl.strip().replace("\n", " ")[:600])
        if kind == "refusal":
            _report_reply(job, "lỗi refusal", rl)
            if SAFETY_RE.search(rl):
                raise Refused("Muse từ chối: bộ lọc an toàn chặn yêu cầu này. " + _matched_sentence(rl, SAFETY_RE))
            raise Refused("Muse từ chối nội dung: " + _matched_sentence(rl, REFUSAL_RE))
        asked = bool(rl) and bool(ASK_RE.search(rl))  # agent dừng lại hỏi / mời xác nhận → nhắc ngay
        if job.was_busy:
            job.idle_visits += 1
            stalled = toolfail or asked or job.idle_visits >= 2  # hai lần thăm cách nhau ≥ VISIT_GAP_SEC đều thấy đã dừng mà không có thẻ
        else:
            stalled = toolfail or asked or now - base > NOT_STARTED_SEC  # chưa hề bận: máy ảo chưa thức / tin chưa tới
            if not (toolfail or asked):
                sent = getattr(job, "nudges", 0)  # D40 (N8): ghi rõ đã nhắc mấy lần (tiến độ thì runner giữ không tụt)
                job.on_progress(10, "Chờ Muse nhận việc" + (f" · đã nhắc {sent}/{self.retries}" if sent else ""))
        nudges = getattr(job, "nudges", 0)
        if stalled and nudges < self.retries:
            if toolfail:
                # 28/10: công cụ video lỗi 502 — nhắc ngay thì máy chủ vẫn lỗi; nhắn tạo lại trong thread SAU một lúc là ra video
                if not getattr(job, "retry_at", 0):
                    job.retry_at = now + RETRY_BACKOFF[min(nudges, len(RETRY_BACKOFF) - 1)]
                if now < job.retry_at:
                    job.on_progress(
                        None,
                        "Muse lỗi máy chủ (công cụ video) — tự tạo lại trong thread lúc "
                        f"{time.strftime('%H:%M', time.localtime(job.retry_at))} (lần {nudges + 1}/{self.retries})",
                    )
                    return "released"
                job.retry_at = 0
            framing = framing_reply(rl) if not toolfail else ""
            if framing:  # Muse hỏi xác nhận khung hình đích danh → trả lời đúng nguyên văn khung hình đó
                _dbg("muse: thread", job.conv, "hỏi xác nhận khung hình → trả lời nguyên văn:", framing[:120])
                job.on_progress(None, "Muse hỏi xác nhận khung hình — đã trả lời đúng khung hình Muse nêu")
                self._send(page, FRAMING_PREFIX + framing, self._marker(FRAMING_PREFIX + framing))
                job.nudges = nudges + 1
                job.nudged_at, job.was_busy, job.idle_visits = now, False, 0
                return "released"
            txt = self._nudge_text(job)
            _dbg(
                "muse: thread",
                job.conv,
                "dừng mà chưa có thẻ → nhắn tạo lại",
                nudges + 1,
                "/",
                self.retries,
                "(công cụ lỗi)" if toolfail else "(hỏi lại)" if asked else "",
                ":",
                (rl[:1500] if asked else rl[:100]).replace("\n", " | "),
            )
            why = "công cụ lỗi" if toolfail else "hỏi lại" if asked else "dừng"
            job.on_progress(None, f"Muse chưa trả {_what(job.want)} ({why}) — nhắn tạo lại {nudges + 1}/{self.retries}")
            self._send(page, txt, self._marker(txt))
            job.nudges = nudges + 1
            job.nudged_at, job.was_busy, job.idle_visits = now, False, 0
            return "released"
        if stalled:
            _report_reply(job, "lỗi toolfail" if toolfail else "lỗi stalled", rl)
            if toolfail:  # giao diện giữ task rồi tự tạo lại trong thread này sau ít phút (không chat mới, không đổi tài khoản)
                e = RuntimeError(f"Muse lỗi máy chủ (công cụ video) sau {nudges} lần tạo lại: " + rl.strip().replace("\n", " ")[:160])
                e.kind = "toolfail"  # type: ignore[attr-defined]
                raise e
            # D39 (L12): đã nhắc đủ số lần mà Muse vẫn chỉ trả lời bằng chữ → runner báo lỗi luôn, không chạy lại cả lượt (bench 26/12:
            # một video bị bộ lọc an toàn chặn chạy 4 lượt × 3 lời nhắc, 28 phút vẫn chưa báo).
            e = RuntimeError(f"Muse không ra {_what(job.want)} sau {nudges} lần nhắc: " + (rl.strip().replace("\n", " ")[:200] or "(không có chữ)"))
            e.kind = "stalled"  # type: ignore[attr-defined]
            raise e
        if not job.was_busy and now - base > 2 * NOT_STARTED_SEC + job.max_wait:
            raise RuntimeError("Muse không nhận việc sau " + str(int((now - base) // 60)) + " phút — bấm Tạo lại.")
        return "released"

    def _begin(self, page, task: dict, settings: dict, on_progress, cancel, tmpdir: str, max_wait: float) -> _Job:
        """Trong tab `page`: mở side chat mới, đính kèm ảnh, gửi câu lệnh → job đang chờ thẻ (tab được dùng lại cho câu sau)."""
        prompt = str(task.get("prompt") or "").strip()
        if not prompt:
            raise BadInput("Câu lệnh trống.")
        on_progress(3, "Đang gửi lệnh")
        rc = str(task.get("_retry") or "")
        if task.get("checkOnly") and not (rc and self.side_chat):  # D40 (N3): chỉ dò lại, không bao giờ gửi chat mới
            raise WaitedTooLong("Không còn thread đã gửi để dò lại — không gửi lại.")
        if rc and self.side_chat:
            job = self._begin_retry(page, task, rc, on_progress, cancel, max_wait)
            if job is not None:
                return job
            _dbg("muse: thread cũ không dùng được → gửi chat mới:", rc)
        if not self.side_chat:
            self._wait_idle(page, cancel, 10 * 60, lambda _p, s=None: on_progress(3, s))
        self._fresh_thread(page)
        files, names, note = self._ref_files(task, tmpdir, settings)
        text = self._compose(task, names, note)
        marker = self._brief_marker(text)
        want = _want(task)
        st0 = self._state(page)
        baseline = {c["src"] for c in st0.get(_cards_key(want)) or [] if c.get("src")}
        if files:
            self._attach(page, files, on_progress)
        on_progress(8, "Đang gửi lệnh")
        self._send(page, text, marker)
        conv = self._thread_url(page)
        if conv:  # giao diện lưu convUrl + videoNo vào task → Lấy lại video / Kiểm tra tiến trình mở lại đúng thread này
            on_progress(9, "Đang gửi lệnh", {"conv": conv, "n": 1})
        if want == "image":
            expect = EXPECT_IMAGE_SEC + (30 if files else 0)
            nudge = NUDGE_IMAGE_TEXT
        else:
            dur = int(task.get("duration") or 10)
            expect = EXPECT_SEC.get(dur, 60 + 12 * dur) + (60 if files else 0)
            nudge = NUDGE_TEXT
        job = _Job(page, marker, baseline, cancel, max_wait, on_progress, want, expect, nudge + "\n" + text)
        job.task = task
        job.conv = conv
        return job

    @staticmethod
    def _retry_text(want: str = "video") -> str:
        return f"{RETRY_IMAGE_TEXT if want == 'image' else RETRY_TEXT} ({time.strftime('%H:%M')})"

    def _nudge_text(self, job: _Job) -> str:
        """Lời nhắc khi agent dừng mà không có video: side chat (một brief mỗi thread) → lời nhắn tạo lại ngắn; hội thoại chính → cả brief."""
        return self._retry_text(job.want) if self.side_chat else job.nudge

    def _begin_retry(self, page, task: dict, conv: str, on_progress, cancel, max_wait: float):
        """TẠO LẠI TRONG THREAD CŨ của task: mở đúng thread, có video thì nhận, agent đang chạy thì chờ, còn lại nhắn lời tạo lại ngắn
        (giữ nguyên ảnh đính kèm + mô tả agent đã làm). → job | None (thread không mở được / không có tin của task → gửi chat mới).
        D40 (N3): task "checkOnly" (dò lại sau khi quá giờ chờ) chỉ nhận video có sẵn hoặc chờ agent đang chạy, không nhắc; còn lại
        → WaitedTooLong, không bao giờ gửi lời tạo lại hay chat mới."""
        check_only = bool(task.get("checkOnly"))
        try:
            page.goto(conv, wait_until="domcontentloaded", timeout=60000)
            if not self._wait_page(page, 45000).get("hasComposer"):
                if check_only:
                    raise WaitedTooLong("Dò lại: không mở được thread đã gửi — không gửi lại.")
                return None
            cards, st, _pending, marker = self._find_msg(page, task)
        except WaitedTooLong:
            raise
        except Exception as e:
            if _closed_err(e):
                raise
            _dbg("muse: mở thread cũ lỗi:", str(e)[:120])
            if check_only:
                raise WaitedTooLong("Dò lại: không mở được thread đã gửi — không gửi lại.") from None
            return None
        if st.get("userIdx", -1) < 0:
            if check_only:
                raise WaitedTooLong("Dò lại: thread không còn tin đã gửi — không gửi lại.")
            return None
        on_progress(9, "Tạo lại trong thread cũ", {"conv": conv, "n": 1})
        want = _want(task)
        has_refs = bool((task.get("refs") or {}).get("images"))
        if want == "image":
            expect = EXPECT_IMAGE_SEC + (30 if has_refs else 0)
        else:
            dur = int(task.get("duration") or 10)
            expect = EXPECT_SEC.get(dur, 60 + 12 * dur) + (60 if has_refs else 0)
        job = _Job(page, marker, set(), cancel, max_wait, on_progress, want, expect, RETRY_IMAGE_TEXT if want == "image" else RETRY_TEXT)
        job.task, job.conv = task, conv
        now = time.time()
        if cards and not st.get("busy"):
            _dbg("muse: thread cũ đã có video → nhận luôn:", conv)
            return job  # lần thăm đầu thấy thẻ → tải về
        if st.get("busy") or st.get("approval"):
            job.was_busy, job.started_at = True, now
            if check_only:
                job.nudges = self.retries  # dừng mà không có thẻ → "stalled" ngay, không nhắc thêm
            return job
        if want != "image" and self._pending_cards(st):  # D41 N15: video đã có mà thẻ không mở → nhắn tạo lại chỉ tốn thêm lượt
            raise WaitedTooLong("Dò lại thread: Muse đã gửi thẻ video nhưng thẻ không mở được — không gửi lại (lấy lại bằng recover-video).")
        if check_only:
            raise WaitedTooLong(f"Dò lại thread: Muse vẫn chưa trả {_what(want)} — không gửi lại.")
        txt = self._retry_text(want)
        self._send(page, txt, self._marker(txt))
        job.nudged_at = now
        _dbg("muse: đã nhắn tạo lại trong thread cũ:", conv)
        return job

    @staticmethod
    def _thread_url(page, wait_sec: float = 12) -> str:
        """URL hội thoại sau khi gửi tin đầu: /thread/new → /thread/<id> (đo 20/10). Hội thoại chính → URL trang chủ."""
        t0 = time.time()
        while time.time() - t0 < wait_sec:
            u = (page.url or "").split("?")[0]
            if "/thread/" in u and not u.rstrip("/").endswith("/thread/new"):
                return u
            if "/thread/" not in u:
                return u
            page.wait_for_timeout(500)
        return (page.url or "").split("?")[0]

    @staticmethod
    def _conv_of(task: dict) -> str:
        """URL thread Muse đã lưu trong task (convUrl / conv / convs[-1]) → "" nếu chưa có."""
        for u in (task.get("convUrl"), task.get("conv"), ((task.get("convs") or [{}])[-1] or {}).get("conv")):
            u = str(u or "").split("?")[0]
            if "muse.ai" in u and "/thread/" in u and not u.rstrip("/").endswith("/thread/new"):
                return u
        return ""

    def _finish(self, job: _Job, settings: dict, cards: list, page=None) -> dict:
        """Job đã có thẻ → tải video về thư mục của task (từ tab đang mở thread) → kết quả cho giao diện."""
        task, on_progress = job.task, job.on_progress
        page = page or job.page
        if job.want == "image":
            return self._finish_image(job, settings, cards, page)
        card = cards[-1]
        prompt = str(task.get("prompt") or "").strip()
        on_progress(88, "Đang lấy link")
        out_dir = task.get("outDir") or settings.get("videoDir") or media.app_dir()
        os.makedirs(out_dir, exist_ok=True)
        base = _d._video_base(task, settings, prompt)
        fname = f"{base}-{time.strftime('%Y%m%d-%H%M%S')}.mp4"
        path = os.path.join(out_dir, fname)
        try:
            self._download_video(page, card, path, on_progress)
        except Exception:
            try:
                if os.path.exists(path):
                    os.remove(path)  # tệp dở → người gọi thử lại sau
            except OSError:
                pass
            raise
        ff = settings.get("ffmpeg") or ""
        w, h, dur = int(card.get("w") or 0), int(card.get("h") or 0), float(card.get("dur") or 0)
        if not (w and h and dur):  # thẻ chưa nạp xong trong trang (tải qua nút Download) → đo từ tệp
            try:
                pw, ph, pd = media._probe_video(ff, path)
                w, h, dur = w or pw, h or ph, dur or pd
            except Exception:  # noqa: BLE001
                pass
        on_progress(100, "Xong")
        return {
            "file": fname,
            "path": path,
            "sizeMb": media.file_size_mb(path),
            "url": "",
            "duration": round(dur, 2) or None,
            "width": w or None,
            "height": h or None,
            "conv": job.conv,
            "n": 1,
        }

    # ------------------------------------------------------------ lấy lại video / dò hội thoại cũ
    def _cards_of(self, page, marker: str, wait_msg: float = 20, wait_card: float = 30, wait_media: float = 60, want: str = "video") -> tuple:
        """Thẻ video của task trong hội thoại vừa mở lại → (thẻ đã nạp xong, state, còn thẻ đang nạp?). Đo 20/10 khi mở thẳng URL
        thread: ô soạn hiện sau 0,8 s, tin nhắn sau ~5 s, THẺ video chỉ hiện khi dữ liệu blob đã về (~25 s) → sau khi thấy tin của
        task mà agent không bận thì vẫn phải chờ thẻ tới wait_card giây rồi mới kết luận "không có video"."""
        t0 = time.time()
        st: dict = self._state(page, marker)
        while st.get("userIdx", -1) < 0 and time.time() - t0 < wait_msg:
            page.wait_for_timeout(1000)
            st = self._state(page, marker)
        if st.get("userIdx", -1) < 0:
            return [], st, False
        t1 = time.time()
        seen_at, clicked_at = 0.0, 0.0  # D41: thẻ chờ mở hiện lúc nào, bấm lần gần nhất lúc nào
        while True:
            mine = [c for c in st.get(_cards_key(want)) or [] if c.get("src") and c.get("idx", -1) > st["userIdx"]]
            if mine and not st.get("busy") and not st.get("approval"):
                return mine, st, False  # 26/10: tải ngay qua nút Download (máy chủ) — không chờ blob nạp xong (có khi hàng phút)
            if st.get("busy") or st.get("approval"):
                return [], st, bool(mine)  # agent còn chạy → người gọi xếp "working"
            pending = self._pending_cards(st) if want != "image" else []
            now = time.time()
            if pending:  # D41 (N12): thẻ chưa mở thì không có <video> → chờ rồi bấm mở, bấm lại nếu chưa mở
                seen_at = seen_at or now
                if now - seen_at > CARD_OPEN_SEC:
                    return [], st, False
                if now - seen_at >= CARD_CLICK_DELAY and (not clicked_at or now - clicked_at >= CARD_RECLICK_SEC):
                    try:
                        self._open_card(page, pending[-1])
                    except Exception as e:
                        if _closed_err(e):
                            raise
                        _dbg("muse: bấm mở thẻ video lỗi (dò lại):", _click_reason(e))
                    clicked_at = time.time()
            elif now - t1 > wait_card:
                return [], st, False
            page.wait_for_timeout(2000)
            st = self._state(page, marker)

    # ------------------------------------------------------------ ảnh (D36)
    def _full_image(self, page, card: dict) -> tuple:
        """Ảnh trong thẻ chỉ là bản xem trước 498×885 (spike S5). Bấm "Open generated image …" của thẻ → hộp xem ảnh có bản đầy đủ
        (1152×2048) → (src, rộng, cao) của ảnh lớn nhất trong hộp. Không mở được thì trả ảnh của thẻ."""
        src, w, h = card.get("src") or "", int(card.get("w") or 0), int(card.get("h") or 0)
        try:
            sel = f'{IMAGE_CARD}:has(img[src="{src}"]) button[aria-label^="Open"]' if src else f'{IMAGE_CARD} button[aria-label^="Open"]'
            page.locator(sel).last.click(timeout=10000)
            best: dict = {}
            for _ in range(10):
                page.wait_for_timeout(800)
                imgs = page.evaluate(VIEWER_IMAGES_JS) or []
                best = max(imgs, key=lambda i: int(i.get("w") or 0) * int(i.get("h") or 0), default={})
                if int(best.get("w") or 0) > w:
                    break
            if int(best.get("w") or 0) * int(best.get("h") or 0) > w * h and best.get("src"):
                src, w, h = best["src"], int(best["w"]), int(best["h"])
        except Exception as e:
            if _closed_err(e):
                raise
            _dbg("muse: không mở được hộp xem ảnh → dùng ảnh của thẻ:", str(e)[:120])
        finally:
            try:
                page.keyboard.press("Escape")
            except Exception:  # noqa: BLE001
                pass
        return src, w, h

    def _finish_image(self, job: _Job, settings: dict, cards: list, page) -> dict:
        """Job ảnh đã có thẻ → đọc blob của bản đầy đủ ra tệp (đuôi theo Content-Type) → kết quả cho runner."""
        task, on_progress = job.task, job.on_progress
        on_progress(90, "Đang lấy ảnh")
        src, w, h = self._full_image(page, cards[-1])
        out_dir = task.get("outDir") or settings.get("videoDir") or media.app_dir()
        os.makedirs(out_dir, exist_ok=True)
        base = f"{_d._video_base(task, settings, str(task.get('prompt') or '').strip())}-{time.strftime('%Y%m%d-%H%M%S')}"
        tmp = os.path.join(out_dir, f".{base}.part")
        try:
            ctype = self._blob_to_file(page, src, tmp) or "image/webp"
        except Exception:
            if os.path.exists(tmp):
                os.remove(tmp)
            raise
        ext = ".png" if "png" in ctype else ".jpg" if "jpe" in ctype else ".webp"
        path = os.path.join(out_dir, base + ext)
        os.replace(tmp, path)
        on_progress(100, "Xong")
        return {
            "file": base + ext,
            "path": path,
            "sizeMb": media.file_size_mb(path),
            "url": "",
            "width": w or None,
            "height": h or None,
            "contentType": ctype.split(";")[0].strip() or "image/webp",
            "conv": getattr(job, "conv", "") or "",
        }

    # ------------------------------------------------------------ kéo video từ Library của tài khoản

    # ------------------------------------------------------------ tài khoản
    @staticmethod
    def _proxy_ok(account: dict) -> None:
        px = account.get("proxy") or {}
        if not px.get("host"):
            return
        r = proxy_check(dict(px))
        if not r.get("alive"):
            raise RuntimeError(f"Proxy {px['host']}:{px.get('port')} của tài khoản không dùng được ({r.get('error') or 'không kết nối được'}).")

    def _login_check(self, account: dict) -> str:
        """→ "in" | "out" | "busy"."""
        lock = self._lock_for(account)
        if not lock.acquire(blocking=False):
            return "busy"
        self._own(self._profile(account), "check")
        try:
            with sync_playwright() as p:
                ctx = self._launch(p, account, headless=True, passive=True)
                try:
                    try:
                        st = self._session(ctx)
                        if st == "out" and self._load_cookies(ctx, account, force=True):
                            st = self._session(ctx)
                    except Exception as e:  # noqa: BLE001
                        self._proxy_ok(account)
                        reason = str(e).splitlines()[0].replace("Page.evaluate: ", "").replace("Page.goto: ", "")[:90]
                        raise RuntimeError(f"Không kết nối được muse.ai ({reason}) — kiểm tra mạng / proxy của tài khoản.") from None
                    if st:
                        return st
                    page = ctx.pages[0] if ctx.pages else ctx.new_page()
                    page.goto(HOME_URL, wait_until="domcontentloaded", timeout=60000)
                    pst = self._wait_page(page, 45000)
                    if pst.get("hasComposer"):
                        return "in"
                    if pst.get("login"):
                        return "out"
                    raise RuntimeError("muse.ai chưa tải xong (mạng / proxy chậm) — kiểm tra lại sau.")
                finally:
                    try:
                        ctx.close()
                    except Exception:  # noqa: BLE001
                        pass
        finally:
            self._disown(self._profile(account))
            lock.release()

    def check_account(self, account):
        st = self._login_check(account)
        if st == "busy":
            return {"status": "busy", "message": "Tài khoản đang chạy lô — chưa kiểm lúc này."}
        if st == "out":
            return {"status": "die", "message": "Tài khoản chưa đăng nhập trên muse.ai (DIE) — cookie đã hết hạn, dán cookie mới cho tài khoản này."}
        return {"status": "ready", "message": ""}
