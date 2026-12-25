# Từ TOOL-MUSE (gói MUSE-VIDEO-JELLY, 25/12/2026), backend/media.py — chỉ giữ phần engine Muse dùng.
"""Thư mục dữ liệu, tên tệp an toàn, đo video bằng ffprobe (không bắt buộc)."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata

CREATE_NO_WINDOW = 0x08000000 if sys.platform.startswith("win") else 0


# ------------------------------------------------------------------ thư mục dữ liệu (tool-muse; thay state.py của Seedance Studio Pro)
def data_dir() -> str:
    """TOOL_MUSE_DATA_DIR (image đặt /data); không có thì thư mục riêng của người dùng, tách khỏi TOOL-MUSE gốc."""
    base = os.environ.get("TOOL_MUSE_DATA_DIR") or ""
    if not base:
        if sys.platform.startswith("win"):
            base = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "support-creatives", "tool-muse")
        else:
            base = os.path.join(os.path.expanduser("~"), ".local", "share", "support-creatives", "tool-muse")
    os.makedirs(base, exist_ok=True)
    return base


def profiles_dir() -> str:
    d = os.path.join(data_dir(), "profiles")
    os.makedirs(d, exist_ok=True)
    return d


def app_dir() -> str:
    """Thư mục video mặc định khi việc không ghi outDir (bản gốc: thư mục cài tool)."""
    d = os.path.join(data_dir(), "videos")
    os.makedirs(d, exist_ok=True)
    return d


# ------------------------------------------------------------------ tiện ích
def slug(s: str, n: int = 48) -> str:
    s = unicodedata.normalize("NFD", str(s)).encode("ascii", "ignore").decode()
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return s[:n] or "video"


def safe_name(s: str, n: int = 60) -> str:
    """Tên tệp an toàn trên Windows mà vẫn giữ nguyên chữ (có dấu, hoa/thường, _ .): bỏ ký tự cấm, gộp khoảng trắng."""
    s = unicodedata.normalize("NFC", str(s or ""))
    s = re.sub(r"[\\/:*?\"<>|\x00-\x1f]+", "-", s)
    s = re.sub(r"\s+", " ", s).strip(" .-")
    return s[:n].rstrip(" .-")


def find_ffmpeg(configured: str = "") -> str:
    for c in (configured, shutil.which("ffmpeg") or ""):
        if c and os.path.isfile(c):
            return c
    return ""


def file_size_mb(path: str) -> float:
    try:
        return round(os.path.getsize(path) / 1048576, 2)
    except OSError:
        return 0.0


def _ffprobe(ffmpeg: str) -> str:
    cand = os.path.join(os.path.dirname(ffmpeg), "ffprobe.exe" if ffmpeg.lower().endswith(".exe") else "ffprobe")
    return cand if os.path.isfile(cand) else (shutil.which("ffprobe") or "")


def duration_of(ffmpeg: str, path: str) -> float:
    """Độ dài video (giây) qua ffprobe; không đo được → 0."""
    probe = _ffprobe(ffmpeg) if ffmpeg else (shutil.which("ffprobe") or "")
    if not probe or not os.path.exists(path):
        return 0.0
    try:
        out = subprocess.run(
            [probe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
            capture_output=True,
            text=True,
            timeout=30,
            creationflags=CREATE_NO_WINDOW,
        )
        return float((out.stdout or "0").strip() or 0)
    except Exception:  # noqa: BLE001
        return 0.0


def _probe_video(ffmpeg: str, path: str) -> tuple:
    """→ (rộng, cao, độ dài HÌNH giây) qua ffprobe; luồng hình không ghi độ dài → độ dài tệp; không đo được → 0."""
    probe = _ffprobe(ffmpeg)
    w = h = 0
    dur = 0.0
    if probe:
        try:
            out = subprocess.run(
                [probe, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,duration", "-of", "json", path],
                capture_output=True,
                text=True,
                timeout=30,
                creationflags=CREATE_NO_WINDOW,
            )
            st = (json.loads(out.stdout or "{}").get("streams") or [{}])[0]
            w, h = int(st.get("width") or 0), int(st.get("height") or 0)
            dur = float(st.get("duration") or 0)
        except Exception:  # noqa: BLE001
            pass
    return w, h, dur or duration_of(ffmpeg, path)
