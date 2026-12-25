# Từ TOOL-MUSE (gói MUSE-VIDEO-JELLY, 25/12/2026), backend/media.py — chép nguyên văn; phần sửa nằm ở các commit sau.
"""ffmpeg: xuất video từ timeline, ảnh thu nhỏ, ảnh giữ chỗ."""
from __future__ import annotations

import base64
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.parse

CREATE_NO_WINDOW = 0x08000000 if sys.platform.startswith("win") else 0


# ------------------------------------------------------------------ tiện ích
def app_dir() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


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
    cands = [configured, os.path.join(app_dir(), "bin", "ffmpeg.exe"), os.path.join(app_dir(), "bin", "ffmpeg"),
             shutil.which("ffmpeg") or "", r"C:\ffmpeg\bin\ffmpeg.exe"]
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return ""


def _fnv(s: str) -> int:
    h = 2166136261
    for ch in s:
        h ^= ord(ch)
        h = (h * 16777619) & 0xFFFFFFFF
    return h


def placeholder_thumb(seed: str, ratio: str, label: str = "") -> str:
    """Ảnh SVG giữ chỗ (data URI) cùng thuật toán với data.js — dùng khi không có file thật."""
    h = _fnv(seed)
    h1, h2 = h % 360, (h % 360 + 50 + ((h >> 8) % 90)) % 360
    w, hh = (320, 180) if ratio == "16:9" else (180, 320)
    m = min(w, hh)
    txt = (f'<text x="50%" y="52%" text-anchor="middle" font-family="sans-serif" font-size="{m * 0.1}" '
           f'font-weight="700" fill="rgba(255,255,255,.75)">{label}</text>') if label else ""
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{hh}" viewBox="0 0 {w} {hh}">'
           f'<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="hsl({h1} 48% 30%)"/>'
           f'<stop offset="1" stop-color="hsl({h2} 55% 12%)"/></linearGradient></defs>'
           f'<rect width="100%" height="100%" fill="url(#g)"/>'
           f'<circle cx="{w * 0.28}" cy="{hh * 0.32}" r="{m * 0.3}" fill="hsl({h2} 70% 62% / .18)"/>'
           f'<circle cx="{w * 0.74}" cy="{hh * 0.72}" r="{m * 0.22}" fill="hsl({h1} 80% 72% / .14)"/>{txt}</svg>')
    return "data:image/svg+xml;charset=utf-8," + urllib.parse.quote(svg)


THUMB_DIR = ""  # Api đặt = <thư mục dữ liệu>\blobs\thumbs → ảnh thu nhỏ video lưu thành tệp, giao diện dùng file:/// (2.2.18)


def set_thumb_dir(path: str) -> None:
    global THUMB_DIR
    THUMB_DIR = path or ""


def save_thumb(data: bytes, ext: str = "jpg") -> str:
    """Ảnh nhỏ → tệp trong THUMB_DIR (tên = băm nội dung) → URL file:///; chưa đặt THUMB_DIR / lỗi → "" (người gọi dùng data URI).
    28/10: 995 ảnh thu nhỏ base64 (26 MB) nằm trong state → mỗi lần mở tool đẩy 35,6 MB qua cầu nối pywebview → mở rất chậm."""
    if not THUMB_DIR or not data:
        return ""
    try:
        import hashlib
        import pathlib
        os.makedirs(THUMB_DIR, exist_ok=True)
        p = os.path.join(THUMB_DIR, hashlib.sha1(data).hexdigest()[:20] + "." + ext)
        if not os.path.exists(p):
            with open(p + ".tmp", "wb") as fh:
                fh.write(data)
            os.replace(p + ".tmp", p)
        return pathlib.Path(p).as_uri()
    except Exception:  # noqa: BLE001
        return ""


def video_thumb(ffmpeg: str, path: str, ratio: str, fallback_seed: str = "") -> str:
    """Lấy 1 khung hình làm ảnh thu nhỏ JPEG: tệp trong THUMB_DIR (URL file:///) hoặc data URI. Lỗi → ảnh giữ chỗ."""
    if ffmpeg and os.path.exists(path):
        try:
            out = subprocess.run(
                [ffmpeg, "-v", "error", "-ss", "0.3", "-i", path, "-frames:v", "1", "-vf", "scale=320:-2",
                 "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1"],
                capture_output=True, timeout=30, creationflags=CREATE_NO_WINDOW,
            )
            if out.returncode == 0 and out.stdout:
                return save_thumb(out.stdout) or "data:image/jpeg;base64," + base64.b64encode(out.stdout).decode()
        except Exception:  # noqa: BLE001
            pass
    return placeholder_thumb(fallback_seed or path, ratio)


_IMG_THUMBS: dict = {}


def image_thumb(path: str, max_side: int = 160, ffmpeg: str = "") -> str:
    """Ảnh trên máy → ảnh nhỏ JPEG (data URI) cho giao diện; lỗi → "". Đo 18/10: ảnh tham chiếu gốc 2560×1440 hiện 24px trên
    từng thẻ task vẫn bị WebView giải mã đủ cỡ — 15 thẻ × 4 ảnh ≈ 460 triệu điểm ảnh, giao diện ngốn ~1,3 GB RAM."""
    try:
        key = (path, os.path.getmtime(path), max_side)
    except (OSError, TypeError, ValueError):
        return ""
    if key in _IMG_THUMBS:
        return _IMG_THUMBS[key]
    data = b""
    try:
        from PIL import Image  # noqa: PLC0415 — không có Pillow thì dùng ffmpeg

        with Image.open(path) as im:
            im.draft("RGB", (max_side, max_side))
            im.thumbnail((max_side, max_side))
            buf = io.BytesIO()
            im.convert("RGB").save(buf, "JPEG", quality=80)
            data = buf.getvalue()
    except Exception:  # noqa: BLE001
        ff = find_ffmpeg(ffmpeg)
        if ff:
            try:
                out = subprocess.run(
                    [ff, "-v", "error", "-i", path, "-frames:v", "1",
                     "-vf", f"scale='min({max_side},iw)':'min({max_side},ih)':force_original_aspect_ratio=decrease",
                     "-f", "image2pipe", "-vcodec", "mjpeg", "pipe:1"],
                    capture_output=True, timeout=20, creationflags=CREATE_NO_WINDOW,
                )
                data = out.stdout if out.returncode == 0 else b""
            except Exception:  # noqa: BLE001
                data = b""
    res = "data:image/jpeg;base64," + base64.b64encode(data).decode() if data else ""
    _IMG_THUMBS[key] = res
    return res


def file_size_mb(path: str) -> float:
    try:
        return round(os.path.getsize(path) / 1048576, 2)
    except OSError:
        return 0.0


def _ffprobe(ffmpeg: str) -> str:
    cand = os.path.join(os.path.dirname(ffmpeg), "ffprobe.exe" if ffmpeg.lower().endswith(".exe") else "ffprobe")
    return cand if os.path.isfile(cand) else (shutil.which("ffprobe") or "")


def has_audio(ffmpeg: str, path: str) -> bool:
    probe = _ffprobe(ffmpeg)
    if not probe:
        return True
    try:
        out = subprocess.run([probe, "-v", "error", "-select_streams", "a", "-show_entries", "stream=codec_type",
                              "-of", "csv=p=0", path], capture_output=True, text=True, timeout=20,
                             creationflags=CREATE_NO_WINDOW)
        return "audio" in out.stdout
    except Exception:  # noqa: BLE001
        return True


def duration_of(ffmpeg: str, path: str) -> float:
    """Độ dài video (giây) qua ffprobe; không đo được → 0."""
    probe = _ffprobe(ffmpeg) if ffmpeg else (shutil.which("ffprobe") or "")
    if not probe or not os.path.exists(path):
        return 0.0
    try:
        out = subprocess.run([probe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                             capture_output=True, text=True, timeout=30, creationflags=CREATE_NO_WINDOW)
        return float((out.stdout or "0").strip() or 0)
    except Exception:  # noqa: BLE001
        return 0.0


def last_frame(ffmpeg: str, path: str, out_path: str) -> str:
    """Khung hình CUỐI của video → JPEG (dùng cho Nối dài: video mới bắt đầu đúng từ khung này)."""
    if not ffmpeg:
        raise RuntimeError("Nối dài cần ffmpeg để lấy khung hình cuối — đặt ffmpeg.exe vào thư mục bin/ cạnh tool.")
    if not path or not os.path.exists(path):
        raise RuntimeError("Không thấy file video gốc để nối dài (file đã bị xoá hoặc là kết quả mô phỏng).")
    for args in (["-sseof", "-0.25", "-i", path], ["-i", path, "-vf", "reverse"]):
        try:
            subprocess.run([ffmpeg, "-v", "error", "-y", *args, "-frames:v", "1", "-q:v", "2", out_path],
                           capture_output=True, timeout=90, creationflags=CREATE_NO_WINDOW)
        except Exception:  # noqa: BLE001
            continue
        if os.path.exists(out_path) and os.path.getsize(out_path) > 1000:
            return out_path
    raise RuntimeError("ffmpeg không lấy được khung hình cuối của video gốc.")


def keyframes(ffmpeg: str, path: str, out_dir: str, count: int = 12, width: int = 720) -> list:
    """Trích `count` khung hình rải đều theo thời gian → [(giây, đường dẫn jpg)] (dùng cho phân tích Kịch bản)."""
    if not ffmpeg or not os.path.exists(path):
        return []
    dur = duration_of(ffmpeg, path)
    if dur <= 0:
        dur = 60.0
    count = max(1, min(count, int(dur) + 1))
    out = []
    for i in range(count):
        t = dur * (i + 0.5) / count
        fp = os.path.join(out_dir, f"khung-{i + 1:02d}.jpg")
        try:
            subprocess.run([ffmpeg, "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", path, "-frames:v", "1",
                            "-vf", f"scale={width}:-2", "-q:v", "3", fp], capture_output=True, timeout=60, creationflags=CREATE_NO_WINDOW)
        except Exception:  # noqa: BLE001
            continue
        if os.path.exists(fp) and os.path.getsize(fp) > 500:
            out.append((round(t, 1), fp))
    return out


def image_data_url(ffmpeg: str, path: str, max_side: int = 1280) -> str:
    """Ảnh trên máy → data URL JPEG (thu nhỏ bằng ffmpeg nếu có) để giao diện hiển thị/dùng làm ảnh tham chiếu."""
    if ffmpeg and os.path.exists(path):
        try:
            out = subprocess.run(
                [ffmpeg, "-v", "error", "-i", path, "-frames:v", "1",
                 "-vf", f"scale='min({max_side},iw)':'min({max_side},ih)':force_original_aspect_ratio=decrease",
                 "-f", "image2pipe", "-vcodec", "mjpeg", "-q:v", "3", "pipe:1"],
                capture_output=True, timeout=30, creationflags=CREATE_NO_WINDOW)
            if out.returncode == 0 and out.stdout:
                return "data:image/jpeg;base64," + base64.b64encode(out.stdout).decode()
        except Exception:  # noqa: BLE001
            pass
    with open(path, "rb") as fh:
        data = fh.read()
    mime = "image/png" if data[:4] == b"\x89PNG" else "image/webp" if data[8:12] == b"WEBP" else "image/jpeg"
    return f"data:{mime};base64," + base64.b64encode(data).decode()


def _font_path() -> str:
    for name in ("arial.ttf", "segoeui.ttf", "tahoma.ttf", "DejaVuSans.ttf"):
        for base in (r"C:\Windows\Fonts", "/usr/share/fonts/truetype/dejavu", "/Library/Fonts"):
            p = os.path.join(base, name)
            if os.path.isfile(p):
                return p
    return ""


def _ff_path(p: str) -> str:
    """Đường dẫn trong filtergraph: dùng '/', escape ':' ."""
    return p.replace("\\", "/").replace(":", r"\:")


# ------------------------------------------------------------------ xuất video
def export(project: dict, out_dir: str, ffmpeg: str, settings: dict, on_progress=None) -> dict:
    ratio = project.get("ratio") or "9:16"
    W, H = (1080, 1920) if ratio == "9:16" else (1920, 1080)
    items = project.get("items") or []
    clips = sorted([i for i in items if i.get("type") == "video"], key=lambda c: float(c.get("start") or 0))
    texts = [i for i in items if i.get("type") == "text" and str(i.get("text") or "").strip()]
    musics = [i for i in items if i.get("type") == "music"]
    if not clips:
        raise RuntimeError("Timeline chưa có clip video.")
    for c in clips:
        if not c.get("path") or not os.path.exists(c["path"]):
            raise RuntimeError(f"Clip '{c.get('name', '?')}' không có file trên máy — chỉ clip tạo thật mới xuất được.")

    orig_audio = bool(project.get("originalAudio", True))
    total = max(float(c["start"]) + float(c["dur"]) for c in clips)
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, f"xuat-{time.strftime('%Y%m%d-%H%M%S')}.mp4")

    tmpdir = tempfile.mkdtemp(prefix="ssp-export-")
    try:
        args = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-nostats", "-progress", "pipe:1"]
        for c in clips:
            args += ["-i", c["path"]]
        music_inputs = []
        music_dirs = [os.path.join(os.path.dirname(out_dir.rstrip("\\/")), "Nhac"), os.path.join(settings.get("dataDir", ""), "music")]
        for m in musics:
            mp = m.get("path") or ""
            if not os.path.isfile(mp):
                for d in music_dirs:
                    cand = os.path.join(d, str(m.get("name") or ""))
                    if os.path.isfile(cand):
                        mp = cand
                        break
            if os.path.isfile(mp):
                if m.get("loop", True):
                    args += ["-stream_loop", "-1"]
                args += ["-i", mp]
                music_inputs.append(m)

        n = len(clips)
        f = []
        audio_ok = [orig_audio and has_audio(ffmpeg, c["path"]) for c in clips]
        for i, c in enumerate(clips):
            dur = float(c["dur"])
            speed = max(0.25, float(c.get("speed") or 1))
            zoom = max(1.0, float(c.get("zoom") or 1))
            chain = f"[{i}:v]trim=start=0:duration={dur * speed:.3f},setpts=(PTS-STARTPTS)/{speed:.3f}"
            if c.get("fit", True):
                chain += f",scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}"
            else:
                chain += f",scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2"
            if zoom > 1.001:
                chain += f",scale=iw*{zoom:.3f}:ih*{zoom:.3f},crop={W}:{H}"
            chain += f",setsar=1,fps=30,format=yuv420p[v{i}]"
            f.append(chain)
            if orig_audio:
                if audio_ok[i]:
                    tempo = min(2.0, max(0.5, speed))
                    f.append(f"[{i}:a]atrim=start=0:duration={dur * speed:.3f},asetpts=PTS-STARTPTS,atempo={tempo:.3f},aresample=44100[a{i}]")
                else:
                    f.append(f"aevalsrc=0:d={dur:.3f}:s=44100[a{i}]")
        if orig_audio:
            f.append("".join(f"[v{i}][a{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=1[vcat][acat]")
        else:
            f.append("".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[vcat]")

        # chữ
        font = _font_path()
        draw = []
        for k, t in enumerate(texts):
            tf = os.path.join(tmpdir, f"t{k}.txt")
            with open(tf, "w", encoding="utf-8") as fh:
                fh.write(str(t.get("text") or ""))
            size = max(8, float(t.get("size") or 36)) * min(W, H) / 1080
            align = int(t.get("align") or 0)
            xs = ["w*0.06", "(w-text_w)/2", "w*0.94-text_w"][align % 3]
            ys = ["h*0.07", "(h-text_h)/2", "h*0.93-text_h"][align // 3]
            color = str(t.get("color") or "#ffffff").lstrip("#")
            opt = (f"drawtext=textfile='{_ff_path(tf)}':fontsize={size:.0f}:fontcolor=0x{color}:x={xs}:y={ys}"
                   f":box=1:boxcolor=black@0.45:boxborderw=14"
                   f":enable='between(t,{float(t.get('start') or 0):.3f},{float(t.get('end') or total):.3f})'")
            if font:
                opt += f":fontfile='{_ff_path(font)}'"
            draw.append(opt)
        f.append("[vcat]" + (",".join(draw) if draw else "null") + "[vout]")

        # nhạc
        a_in = ["[acat]"] if orig_audio else []
        base_idx = n
        for j, m in enumerate(music_inputs):
            vol = max(0.0, min(2.0, float(m.get("volume") or 60) / 100))
            f.append(f"[{base_idx + j}:a]atrim=start=0:duration={total:.3f},asetpts=PTS-STARTPTS,volume={vol:.2f},aresample=44100[m{j}]")
            a_in.append(f"[m{j}]")
        if len(a_in) > 1:
            f.append("".join(a_in) + f"amix=inputs={len(a_in)}:duration=first:dropout_transition=0:normalize=0[aout]")
        elif len(a_in) == 1:
            f.append(a_in[0] + "acopy[aout]")

        args += ["-filter_complex", ";".join(f), "-map", "[vout]"]
        if a_in:
            args += ["-map", "[aout]", "-c:a", "aac", "-b:a", "192k"]
        else:
            args += ["-an"]
        args += ["-t", f"{total:.3f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-movflags", "+faststart", out_path]

        proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                encoding="utf-8", errors="replace", creationflags=CREATE_NO_WINDOW)
        assert proc.stdout is not None
        for line in proc.stdout:
            line = line.strip()
            if line.startswith("out_time_us=") or line.startswith("out_time_ms="):
                try:
                    us = int(line.split("=", 1)[1])
                    if on_progress:
                        on_progress(min(99.0, us / 1_000_000 / total * 100))
                except ValueError:
                    pass
        err = proc.stderr.read() if proc.stderr else ""
        if proc.wait() != 0:
            raise RuntimeError("ffmpeg lỗi: " + (err.strip().splitlines() or ["không rõ"])[-1][:300])
        if on_progress:
            on_progress(100)
        return {"file": os.path.basename(out_path), "path": out_path, "sizeMb": file_size_mb(out_path)}
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


# ------------------------------------------------------------------ ghép video của một lô (video tổng)
def _probe_video(ffmpeg: str, path: str) -> tuple:
    """→ (rộng, cao, độ dài HÌNH giây) qua ffprobe; luồng hình không ghi độ dài → độ dài tệp; không đo được → 0."""
    import json  # noqa: WPS433

    probe = _ffprobe(ffmpeg)
    w = h = 0
    dur = 0.0
    if probe:
        try:
            out = subprocess.run([probe, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,duration",
                                  "-of", "json", path], capture_output=True, text=True, timeout=30, creationflags=CREATE_NO_WINDOW)
            st = (json.loads(out.stdout or "{}").get("streams") or [{}])[0]
            w, h = int(st.get("width") or 0), int(st.get("height") or 0)
            dur = float(st.get("duration") or 0)
        except Exception:  # noqa: BLE001
            pass
    return w, h, dur or duration_of(ffmpeg, path)


def concat(paths: list, out_path: str, ffmpeg: str, on_progress=None) -> dict:
    """Ghép nhiều video theo thứ tự thành MỘT (video tổng của lô): đưa về khung hình của video đầu (thiếu thì thêm viền),
    30 fps, H.264 + AAC. Đoạn không có tiếng → chèn im lặng; tiếng mỗi đoạn cắt / đệm đúng độ dài HÌNH của đoạn đó
    (tiếng Dola có khi dài / ngắn hơn hình vài chục ms — ghép thẳng thì càng về sau càng lệch tiếng).
    ffmpeg 9 có khi báo "Cannot allocate memory" với một số cặp đoạn (vd đoạn tiếng stereo nối đoạn tiếng mono, hình
    yuvj420p; đảo thứ tự lại thì ghép được) → lỗi thì chuẩn hoá từng đoạn về cùng định dạng rồi ghép lại."""
    try:
        return _concat_once(paths, out_path, ffmpeg, on_progress)
    except RuntimeError as e:
        if not ffmpeg or len([p for p in paths or [] if p]) < 2 or not all(os.path.isfile(str(p)) for p in paths):
            raise
        first_err = e
    tmp = tempfile.mkdtemp(prefix="concat-norm-")
    try:
        W, H = (_probe_video(ffmpeg, str(paths[0]))[:2])
        W, H = (W or 720) - (W or 720) % 2, (H or 1280) - (H or 1280) % 2
        norm = []
        for i, p in enumerate(paths):
            p = str(p)
            d = _probe_video(ffmpeg, p)[2]
            dst = os.path.join(tmp, f"{i:03d}.mp4")
            args = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", p]
            if not has_audio(ffmpeg, p):
                args += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-map", "0:v:0", "-map", "1:a:0", "-shortest"]
            args += ["-vf", f"scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,"
                            f"setsar=1,fps=30,format=yuv420p",
                     "-af", "aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo",
                     "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-c:a", "aac", "-b:a", "192k"]
            if d > 0:
                args += ["-t", f"{d:.3f}"]
            args.append(dst)
            r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace",
                               creationflags=CREATE_NO_WINDOW)
            if r.returncode != 0 or not os.path.isfile(dst):
                raise RuntimeError(f"{first_err} · chuẩn hoá đoạn {i + 1} cũng lỗi: "
                                   + ((r.stderr or "").strip().splitlines() or ["không rõ"])[-1][:200])
            norm.append(dst)
            if on_progress:
                on_progress(min(49.0, (i + 1) / len(paths) * 50))
        prog = (lambda v: on_progress(50 + v / 2)) if on_progress else None
        try:
            return _concat_once(norm, out_path, ffmpeg, prog)
        except RuntimeError as e2:
            raise RuntimeError(f"{first_err} · ghép lại sau khi chuẩn hoá cũng lỗi: {e2}") from e2
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _concat_once(paths: list, out_path: str, ffmpeg: str, on_progress=None) -> dict:
    if not ffmpeg:
        raise RuntimeError("Ghép video cần ffmpeg — đặt ffmpeg.exe vào thư mục bin/ cạnh tool hoặc cài vào PATH.")
    paths = [str(p or "") for p in paths or []]
    if len(paths) < 2:
        raise RuntimeError("Cần ít nhất 2 video để ghép.")
    for p in paths:
        if not os.path.isfile(p):
            raise RuntimeError(f"Không thấy tệp video {os.path.basename(p) or '?'} — tệp đã bị xoá hoặc chuyển chỗ.")
    info = [_probe_video(ffmpeg, p) for p in paths]
    W, H = info[0][0] or 720, info[0][1] or 1280
    W, H = W - W % 2, H - H % 2
    audio = [has_audio(ffmpeg, p) for p in paths]
    any_audio = any(audio)
    total = sum(d for _w, _h, d in info) or 1.0
    f = []
    for i, (_w, _h, d) in enumerate(info):
        cut = f",atrim=0:{d:.3f}" if d > 0 else ""
        f.append(f"[{i}:v]scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,"
                 f"setsar=1,fps=30,format=yuv420p,setpts=PTS-STARTPTS[v{i}]")
        if any_audio:
            if audio[i]:
                f.append(f"[{i}:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,{'apad' + cut + ',' if cut else ''}asetpts=PTS-STARTPTS[a{i}]")
            else:
                f.append(f"anullsrc=r=44100:cl=stereo{cut or ',atrim=0:5'},asetpts=PTS-STARTPTS[a{i}]")
    n = len(paths)
    f.append("".join(f"[v{i}]" + (f"[a{i}]" if any_audio else "") for i in range(n)) + f"concat=n={n}:v=1:a={1 if any_audio else 0}[vout]" + ("[aout]" if any_audio else ""))
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    args = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-nostats", "-progress", "pipe:1"]
    for p in paths:
        args += ["-i", p]
    args += ["-filter_complex", ";".join(f), "-map", "[vout]"]
    args += ["-map", "[aout]", "-c:a", "aac", "-b:a", "192k"] if any_audio else ["-an"]
    args += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-movflags", "+faststart", out_path]
    proc = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                            creationflags=CREATE_NO_WINDOW)
    assert proc.stdout is not None
    for line in proc.stdout:
        if on_progress and line.startswith("out_time_us="):
            try:
                on_progress(min(99.0, int(line.split("=", 1)[1]) / 1_000_000 / total * 100))
            except ValueError:
                pass
    err = proc.stderr.read() if proc.stderr else ""
    if proc.wait() != 0 or not os.path.isfile(out_path):
        try:
            os.remove(out_path)
        except OSError:
            pass
        raise RuntimeError("ffmpeg ghép video lỗi: " + (err.strip().splitlines() or ["không rõ"])[-1][:300])
    return {"file": os.path.basename(out_path), "path": out_path, "sizeMb": file_size_mb(out_path), "duration": round(total, 2)}
