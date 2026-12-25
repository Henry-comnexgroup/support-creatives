# Từ TOOL-MUSE (gói MUSE-VIDEO-JELLY, 25/12/2026), backend/engines/base.py — chép nguyên văn; phần sửa nằm ở các commit sau.
"""Giao diện engine. Engine thật kế thừa lớp này và ghi đè các hàm cần thiết."""

from __future__ import annotations


class Cancelled(Exception):
    """Task bị huỷ từ giao diện."""


class QuotaExceeded(RuntimeError):
    """Tài khoản hết lượt tạo — tool-muse báo lỗi quota kèm mốc, không xoay task sang tài khoản khác."""


class Engine:
    name = "base"
    label = "Engine"
    note = ""
    sources: tuple = ("muse",)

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
                for rest in tasks[i + 1 :]:  # tài khoản đã hết lượt → phần còn lại của lô xoay sang tài khoản khác
                    if not cancels[rest["id"]].is_set():
                        error(rest["id"], str(e), "quota")
                return
            except Exception as e:  # noqa: BLE001
                error(tid, str(e) or e.__class__.__name__)

    def check_account(self, account: dict) -> dict:
        return {}
