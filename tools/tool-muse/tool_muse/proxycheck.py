# Từ TOOL-MUSE (gói MUSE-VIDEO-JELLY, 25/12/2026), backend/proxycheck.py — chép nguyên văn; phần sửa nằm ở các commit sau.
"""Kiểm proxy thật: đi qua proxy lấy IP công khai, đo độ trễ, tra quốc gia."""

from __future__ import annotations

import time

import httpx2

IP_URL = "https://api.ipify.org?format=json"
GEO_URL = "http://ip-api.com/json/{ip}?fields=countryCode"
TIMEOUT = 8


def proxy_url(p: dict, hide_pass: bool = False) -> str:
    scheme = (p.get("scheme") or "http").lower()
    auth = ""
    if p.get("user"):
        auth = f"{p['user']}:{'***' if hide_pass else (p.get('pass') or '')}@"
    return f"{scheme}://{auth}{p['host']}:{p['port']}"


def check(p: dict) -> dict:
    """tool-muse: httpx2[socks] (thư viện app dùng) thay cho requests[socks] của bản gốc."""
    url = proxy_url(p)
    t0 = time.perf_counter()
    try:
        with httpx2.Client(proxy=url, timeout=TIMEOUT, trust_env=False) as client:
            r = client.get(IP_URL)
        r.raise_for_status()
        ms = round((time.perf_counter() - t0) * 1000)
        ip = (r.json() or {}).get("ip", "")
    except Exception as e:  # noqa: BLE001
        return {"alive": False, "ms": 0, "error": _short(e)}
    country = ""
    try:
        g = httpx2.get(GEO_URL.format(ip=ip), timeout=4, trust_env=False)
        country = (g.json() or {}).get("countryCode", "") if g.is_success else ""
    except Exception:  # noqa: BLE001
        pass
    return {"alive": True, "ms": ms, "ip": ip, "country": country}


def _short(e: Exception) -> str:
    s = str(e)
    low = s.lower()
    if "timed out" in low or "timeout" in low:
        return "Không kết nối được tới proxy (hết thời gian chờ)."
    if "407" in s:
        return "Proxy từ chối xác thực (sai user/mật khẩu)."
    if "connection refused" in low or "actively refused" in low:
        return "Proxy từ chối kết nối (sai host/cổng hoặc đã tắt)."
    if "remotedisconnected" in low or "connection aborted" in low or "remote end closed" in low:
        return "Proxy ngắt kết nối, không trả lời (thường do proxy hết hạn hoặc nhà cung cấp đã đổi)."
    return s[:140] or e.__class__.__name__
