"""Cắt bí mật khỏi chuỗi trước khi ghi log hay đưa vào lỗi của việc (SPEC-tool-muse.md, "Log sạch").

Lần thử ngày 2026-12-25: lỗi của Playwright có phần "Call log" in nguyên header Cookie của muse.ai. Mọi chuỗi đi ra ngoài
(log, lỗi trả cho app) đều đi qua redact().
"""

from __future__ import annotations

import re

# Playwright nối "Call log:" và các dòng request (kể cả header) vào cuối thông báo lỗi
_CALL_LOG_RE = re.compile(r"\s*Call log:.*", re.S)
# dòng header bí mật, kiểu "  - cookie: a=b; c=d" hoặc "Authorization: Bearer x"
_HEADER_RE = re.compile(r"(?im)^(\s*-?\s*)(cookie|set-cookie|authorization|proxy-authorization)\s*:.*$")
# user:pass@ trong URL (proxy)
_URL_CRED_RE = re.compile(r"([a-z][a-z0-9+.-]*://)[^\s:/@]+:[^\s@/]+@", re.I)
# Bearer <token> ở giữa câu
_BEARER_RE = re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]+")
# ảnh gửi dạng data URL: không ghi cả khối base64
_DATA_URL_RE = re.compile(r"data:([a-z]+/[a-z0-9.+-]+);base64,[A-Za-z0-9+/=]{16,}", re.I)
# giá trị cookie của muse.ai nếu lọt ở dạng name=value
_MUSE_COOKIE_RE = re.compile(r"\b(hatch_[a-z_]+|__Host-hatch_[a-z_]+|datr)=[^;\s]+", re.I)


def redact(text: object) -> str:
    s = str(text if text is not None else "")
    s = _CALL_LOG_RE.sub(" [Call log đã cắt]", s)
    s = _HEADER_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}: [đã cắt]", s)
    s = _URL_CRED_RE.sub(lambda m: f"{m.group(1)}***@", s)
    s = _BEARER_RE.sub("Bearer [đã cắt]", s)
    s = _DATA_URL_RE.sub(lambda m: f"data:{m.group(1)};base64,[đã cắt]", s)
    return _MUSE_COOKIE_RE.sub(lambda m: f"{m.group(1)}=[đã cắt]", s)
