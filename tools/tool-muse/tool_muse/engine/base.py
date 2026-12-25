# Từ TOOL-MUSE (gói MUSE-VIDEO-JELLY, 25/12/2026), backend/engines/base.py — chép nguyên văn; phần sửa nằm ở các commit sau.
"""Giao diện engine. Engine thật kế thừa lớp này và ghi đè các hàm cần thiết."""
from __future__ import annotations


class Cancelled(Exception):
    """Task bị huỷ từ giao diện."""


class QuotaExceeded(RuntimeError):
    """Tài khoản hết lượt tạo trong ngày — giao diện đánh dấu 'Hết lượt' và xoay task sang tài khoản khác."""


class Engine:
    name = "base"
    label = "Engine"
    note = ""
    # Nhà cung cấp engine chạy được (task["source"] do giao diện gửi): "dola" | "flow" | "muse"
    sources: tuple = ("dola",)

    def __init__(self, cfg: dict, store) -> None:
        self.cfg = cfg
        self.store = store

    # ---- video ----
    def submit(self, task: dict, account: dict, settings: dict, on_progress, cancel) -> dict:
        """Tạo 1 video. Gọi on_progress(pct, stage) định kỳ; kiểm tra cancel.is_set().
        Trả về {"file", "path", "sizeMb", "thumb"}; ném Exception nếu lỗi."""
        raise NotImplementedError

    def submit_batch(self, tasks: list, account: dict, settings: dict, progress, done, error, cancels: dict) -> None:
        """Chạy một LÔ task trên cùng tài khoản. Mặc định: lần lượt từng task bằng submit().
        progress(task_id, pct, stage, meta=None) · done(task_id, result) · error(task_id, msg, kind=None, meta=None)
        kind: 'quota' (hết lượt → xoay tài khoản), 'refusal' (từ chối nội dung), 'requeue' (trả về hàng đợi)."""
        for i, t in enumerate(tasks):
            tid = t["id"]
            if cancels[tid].is_set():
                continue
            try:
                res = self.submit(t, account, settings, lambda p, s=None, m=None, tid=tid: progress(tid, p, s, m), cancels[tid])
                done(tid, res)
            except Cancelled:
                continue
            except QuotaExceeded as e:
                error(tid, str(e), "quota")
                for rest in tasks[i + 1:]:  # tài khoản đã hết lượt → phần còn lại của lô xoay sang tài khoản khác
                    if not cancels[rest["id"]].is_set():
                        error(rest["id"], str(e), "quota")
                return
            except Exception as e:  # noqa: BLE001
                error(tid, str(e) or e.__class__.__name__)

    def reclaim(self, task: dict, account: dict, settings: dict) -> dict:
        """Lấy lại video đã render xong trên tài khoản (task lỗi lúc lấy link / tải về) mà không gửi lệnh mới."""
        raise NotImplementedError("Engine này chưa hỗ trợ lấy lại video — bấm Tạo lại để chạy lại task.")

    def recover(self, account: dict, items: list, settings: dict) -> dict:
        """Dò hội thoại cũ của nhiều task (id hội thoại + số VIDEO) → {"found": {id: kết quả}, "working": [id], "read": [id]}.
        Engine không hỗ trợ → không tìm thấy gì (hàng đợi gửi lại như thường)."""
        return {"found": {}, "working": [], "read": [it.get("id") for it in items or []]}

    # ---- kịch bản phim (màn Tạo kịch bản phim) ----
    def analyze_video(self, source: dict, settings: dict, account: dict | None = None) -> dict:
        raise NotImplementedError("Phân tích video (Kịch bản phim) chưa hỗ trợ trong engine này.")

    def plan_by_length(self, film: dict, opts: dict, settings: dict, account: dict | None = None) -> dict:
        raise NotImplementedError("Lập cảnh theo thời lượng chưa hỗ trợ trong engine này.")

    def edit_scene(self, scene: dict, instruction: str, settings: dict, account: dict | None = None) -> dict:
        raise NotImplementedError("Chỉnh cảnh bằng AI chưa hỗ trợ trong engine này.")

    def character_sheet(self, character: dict, ratio: str, settings: dict, account: dict | None = None) -> dict:
        raise NotImplementedError("Tạo bộ ảnh nhân vật chưa hỗ trợ trong engine này.")

    def scene_images(self, scenes: list, ratio: str, settings: dict, account: dict | None = None) -> list:
        raise NotImplementedError("Tạo ảnh cả phim chưa hỗ trợ trong engine này.")

    def write_seedance_prompts(self, source: dict, per_dir: int, settings: dict, account: dict | None = None) -> dict:
        raise NotImplementedError("Viết bộ prompt Seedance từ video chưa hỗ trợ trong engine này.")

    # ---- ảnh ----
    def generate_images(self, prompt: str, ratio: str, count: int, settings: dict, account: dict | None = None) -> list:
        raise NotImplementedError("Engine này chưa hỗ trợ tạo ảnh.")

    def upscale_image(self, image: dict, settings: dict) -> dict:
        raise NotImplementedError("Engine này chưa hỗ trợ phóng to ảnh.")

    # ---- tài khoản ----
    def login_google(self) -> dict:
        raise NotImplementedError("Engine này chưa hỗ trợ đăng nhập Google.")

    def login_apple(self, email: str, password: str) -> dict:
        raise NotImplementedError("Engine này chưa hỗ trợ đăng nhập Apple ID.")

    def login_muse(self, email: str = "") -> dict:
        """Mở cửa sổ muse.ai cho người dùng tự đăng nhập (email / SĐT + mã OTP) → {"name", "email", "cookies"}."""
        raise NotImplementedError("Engine này chưa hỗ trợ đăng nhập Meta Muse.")

    def refresh_session(self, account: dict) -> bool:
        return True

    def attach_flow(self, account: dict) -> dict:
        raise NotImplementedError("Engine này chưa hỗ trợ gắn Flow.")

    def check_account(self, account: dict) -> dict:
        return {}

    def pull_from_accounts(self, accounts: list, settings: dict) -> list:
        return []

    def open_browser(self, account: dict) -> dict:
        return {"ok": False, "message": "Engine này chưa hỗ trợ mở trình duyệt riêng."}

    def peek(self, account: dict) -> dict:
        """Xem trực tiếp: ảnh chụp mới nhất của trình duyệt đang chạy lô trên tài khoản → {"running", "image", "stage", "at"}."""
        return {"running": False, "message": "Engine này chưa hỗ trợ xem trực tiếp."}

    def logout(self) -> dict:
        return {"ok": True, "message": "Đã đăng xuất."}

    def wipe(self) -> None:
        """Xoá mọi phiên trình duyệt engine đang giữ."""
