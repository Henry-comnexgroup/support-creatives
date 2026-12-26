"""Engine, cầu nối và dữ liệu giả dùng chung cho test của bộ chạy và API."""

import base64
import os

from tool_muse.engine.muse import CHECKPOINT_TEXT, Checkpoint

COOKIES = [{"name": "hatch_sess", "value": "s1", "domain": ".muse.ai", "path": "/"}, {"name": "datr", "value": "d", "domain": ".facebook.com"}]
COOKIES_NEW = [{"name": "hatch_sess", "value": "s2", "domain": ".muse.ai", "path": "/"}]
PROXY = "socks5://user:pass@1.2.3.4:1080"
PNG = "data:image/png;base64," + base64.b64encode(b"\x89PNG one").decode()
THREAD = "https://muse.ai/thread/abc"


class FakeEngine:
    """submit_batch theo từ khóa trong prompt: QUOTA, LOGOUT, CHECKPOINT, REFUSE, TOOLFAIL, STALL, WAIT, FLAKY, CRASH; còn lại ra video."""

    label = "engine giả"

    def __init__(self):
        self.calls = []
        self.check_only = []  # D40 (N3): task dò lại thread "chỉ xem", không gửi lại
        self.probe = None  # D40 (N8): test đọc tiến độ của việc giữa chừng
        self.kinds = []
        self.check = {"status": "ready", "message": ""}

    def submit_batch(self, tasks, account, settings, progress, done, error, cancels):
        for t in tasks:
            self.calls.append((account["id"], t["id"], (t.get("retryConv") or {}).get("conv")))
            self.kinds.append(t.get("kind"))
            self.check_only.append(bool(t.get("checkOnly")))
            progress(t["id"], 50, "Đang render", {"conv": THREAD})
            p = t["prompt"]
            if t.get("checkOnly") and "LATE" in p:  # D41 T3: the late recheck finds the video Muse made after the nudges
                done(t["id"], {"file": t["id"] + ".mp4", "path": "", "conv": THREAD})
                continue
            if t.get("checkOnly") and "STALL" in p:  # D41 T3: the late recheck finds nothing
                error(t["id"], "Dò lại thread: Muse vẫn chưa trả video — không gửi lại.", "waited")
                continue
            if "DROP" in p:  # D40 (N8): sau lời nhắc engine báo lại 10% "Chờ Muse nhận việc"
                progress(t["id"], 44, "Đang render · is working")
                progress(t["id"], 10, "Chờ Muse nhận việc · đã nhắc 1/3")
                if self.probe:
                    self.probe(t["id"])
            if "CRASH" in p:
                raise RuntimeError("Chrome crashed")
            if "QUOTA" in p:
                error(t["id"], "Muse báo hết lượt tạo: You've reached your weekly video generation limit.", "quota")
            elif "LOGOUT" in p:
                error(t["id"], "Muse đã đăng xuất tài khoản này giữa chừng (DIE)", "logout")
            elif "CHECKPOINT" in p:
                raise Checkpoint(CHECKPOINT_TEXT)  # như _open: cả lô dừng
            elif "REFUSE" in p:
                error(t["id"], "Muse từ chối nội dung: I can't help with that", "refusal")
            elif "TOOLFAIL" in p:
                error(t["id"], "Muse lỗi máy chủ (công cụ video) sau 3 lần tạo lại: upstream error 502", "toolfail", {"conv": THREAD})
            elif "STALL" in p:  # D39: đã nhắc đủ số lần mà Muse vẫn chỉ trả lời bằng chữ
                error(t["id"], "Muse không ra video sau 3 lần nhắc: Đang tạo lại video, tôi sẽ gửi file ngay khi hoàn thành.", "stalled")
            elif "WAIT" in p:  # D40 (N3): quá giờ chờ trong một thread đã gửi
                error(t["id"], "Quá 20 phút Muse chưa trả video.", "waited", {"conv": THREAD})
            elif "FALLBACK" in p:  # D41: Muse sent a fallback video with a note
                done(t["id"], {"file": t["id"] + ".mp4", "path": "", "note": "Muse gửi bản thay thế: cận cảnh sản phẩm.", "conv": THREAD})
            elif "FLAKY" in p:  # lỗi khác, không có loại: vẫn thử lại như bản gốc
                error(t["id"], "Không thấy ô soạn tin trên muse.ai", None)
            elif t.get("kind") == "image":
                os.makedirs(t["outDir"], exist_ok=True)
                path = os.path.join(t["outDir"], t["id"] + ".webp")
                with open(path, "wb") as fh:
                    fh.write(b"RIFFwebp")
                done(t["id"], {"file": t["id"] + ".webp", "path": path, "width": 1152, "height": 2048, "contentType": "image/webp", "conv": THREAD})
            else:
                os.makedirs(t["outDir"], exist_ok=True)
                path = os.path.join(t["outDir"], t["id"] + ".mp4")
                with open(path, "wb") as fh:
                    fh.write(b"mp4")
                done(t["id"], {"file": t["id"] + ".mp4", "path": path, "duration": 10.0, "width": 720, "height": 1280, "conv": THREAD})

    def check_account(self, account):
        return dict(self.check)


class FakeBridges:
    def __init__(self):
        self.started, self.stopped = {}, []

    def start(self, port, up):
        self.started[port] = up

    def stop(self, port):
        self.stopped.append(port)

    def free_port(self, taken=()):
        port = 1082
        while port in taken or port in self.started:
            port += 1
        return port
