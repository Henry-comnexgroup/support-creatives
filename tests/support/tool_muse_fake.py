"""An in-memory tool-muse behind httpx2.MockTransport, speaking the API of SPEC-tool-muse.md.

Tests script it: finish(job, video), fail(job, kind, ...), rest(account, ...), and read what the
bridge sent (`requests`, `accounts`, `jobs`).
"""

import itertools
import json
import re
from dataclasses import dataclass, field
from typing import Any

import httpx2

TOKEN = "t" * 32


@dataclass
class FakeToolMuse:
    token: str = TOKEN
    muse_ok: bool = True
    down: bool = False
    accounts: dict[str, dict[str, Any]] = field(default_factory=dict)
    jobs: dict[str, dict[str, Any]] = field(default_factory=dict)
    videos: dict[str, bytes] = field(default_factory=dict)  # every result (video or image)
    types: dict[str, str] = field(default_factory=dict)  # Content-Type of each result
    requests: list[httpx2.Request] = field(default_factory=list)
    acked: list[str] = field(default_factory=list)
    _ids: itertools.count = field(default_factory=lambda: itertools.count(1))

    # ------------------------------------------------------------------ scripting
    def transport(self) -> httpx2.MockTransport:
        return httpx2.MockTransport(self._handle)

    def rest(
        self,
        account_id: str,
        kind: str = "quota",
        until: float = 0,
        reason: str = "",
        msg: str = "",
    ) -> None:
        acc = self.accounts.setdefault(account_id, {"id": account_id, "status": ""})
        acc["cool"] = {
            "errorKind": kind,
            "limitUntil": until,
            "limitReason": reason,
            "limitMsg": msg,
        }
        if kind == "logout":
            acc["status"] = "die"

    def rest_images(
        self, account_id: str, until: float = 0, reason: str = "", msg: str = ""
    ) -> None:
        """D36: the account is out of image quota (video jobs still go)."""
        acc = self.accounts.setdefault(account_id, {"id": account_id, "status": ""})
        acc["imageCool"] = {
            "errorKind": "quota",
            "limitUntil": until,
            "limitReason": reason,
            "limitMsg": msg,
        }

    def finish_image(
        self, job_id: str, image: bytes, content_type: str = "image/webp", size=(1152, 2048)
    ) -> None:
        self.jobs[job_id].update(
            status="done",
            stage="",
            progress=100,
            width=size[0],
            height=size[1],
            duration=None,
            contentType=content_type,
            thread="https://muse.ai/thread/t1",
        )
        self.videos[job_id], self.types[job_id] = image, content_type

    def run(self, job_id: str, stage: str = "Đang render", progress: int = 45) -> None:
        self.jobs[job_id].update(
            status="running", stage=stage, progress=progress, thread="https://muse.ai/thread/t1"
        )

    def finish(self, job_id: str, video: bytes = b"mp4-bytes") -> None:
        self.jobs[job_id].update(
            status="done",
            stage="",
            progress=100,
            width=720,
            height=1280,
            duration=10.0,
            thread="https://muse.ai/thread/t1",
        )
        self.videos[job_id], self.types[job_id] = video, "video/mp4"
        self.jobs[job_id]["contentType"] = "video/mp4"

    def fail(
        self,
        job_id: str,
        kind: str,
        error: str = "",
        until: float = 0,
        reason: str = "",
        msg: str = "",
    ) -> None:
        self.jobs[job_id].update(
            status="failed",
            errorKind=kind,
            error=error,
            limitUntil=until,
            limitReason=reason,
            limitMsg=msg,
        )

    def submitted(self) -> list[dict[str, Any]]:
        return [
            json.loads(r.content)
            for r in self.requests
            if r.method == "POST" and r.url.path == "/jobs"
        ]

    # ------------------------------------------------------------------ the API
    def _handle(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        if self.down:
            raise httpx2.ConnectError("connection refused", request=request)
        if request.headers.get("authorization") != f"Bearer {self.token}":
            return httpx2.Response(
                401, json={"error": "Thiếu hoặc sai token (SC_TOOL_MUSE_TOKEN)."}
            )
        path, method = request.url.path, request.method
        body = json.loads(request.content) if request.content else {}
        if path == "/health":
            return httpx2.Response(
                200,
                json={
                    "version": "fake",
                    "museOk": self.muse_ok,
                    "browser": "chrome",
                    "parallel": 1,
                },
            )
        if m := re.fullmatch(r"/accounts/([^/]+)", path):
            aid = m.group(1)
            if method == "PUT":
                if not any(c.get("name") == "hatch_sess" for c in body.get("cookies") or []):
                    return httpx2.Response(
                        400,
                        json={"error": "Cookie không có hatch_sess: nick chưa đăng nhập muse.ai."},
                    )
                acc = self.accounts.setdefault(aid, {"id": aid, "status": ""})
                changed = [k for k in ("cookies", "proxy") if acc.get(k) != body.get(k)]
                if "cookies" in changed and (acc.get("cool") or {}).get("errorKind") == "logout":
                    acc["cool"], acc["status"] = None, ""
                acc.update(
                    name=body.get("name"), cookies=body.get("cookies"), proxy=body.get("proxy")
                )
                for key in ("timezone", "locale"):  # antidetect-audit F4, optional
                    if key in body:
                        acc[key] = body[key]
                return httpx2.Response(
                    200,
                    json={
                        "id": aid,
                        "changed": changed,
                        "proxyExit": {"country": "US"},
                        "warn": "",
                    },
                )
            acc = self.accounts.get(aid)
            if acc is None:
                return httpx2.Response(404, json={"error": "Không có nick này."})
            cool = acc.get("cool") or {}
            return httpx2.Response(
                200,
                json={
                    "id": aid,
                    "name": acc.get("name"),
                    "status": acc.get("status", ""),
                    "limitKind": cool.get("errorKind", ""),
                    "limitUntil": cool.get("limitUntil", 0),
                    "limitReason": cool.get("limitReason", ""),
                    "limitMsg": cool.get("limitMsg", ""),
                    "busy": False,
                },
            )
        if path == "/jobs" and method == "POST":
            acc = self.accounts.get(body.get("account_id") or "")
            if acc is None:
                return httpx2.Response(400, json={"error": "Chưa có nick này trong tool-muse."})
            kind = body.get("kind") or "video"
            cool = acc.get("cool") or {}
            if kind == "image" and cool.get("errorKind") != "logout":
                cool = acc.get("imageCool") or {}  # D36: a video quota does not stop images
            if cool:
                return httpx2.Response(409, json={"error": "Nick đang nghỉ", **cool})
            jid = f"j-{next(self._ids)}"
            self.jobs[jid] = {
                "id": jid,
                "status": "queued",
                "stage": "Chờ tới lượt",
                "progress": 0,
                "thread": "",
                "error": "",
                "errorKind": "",
                "limitUntil": 0,
                "limitReason": "",
                "limitMsg": "",
                "account": body["account_id"],
                "ref": body.get("ref", ""),
                "kind": kind,
                "contentType": "",
            }
            return httpx2.Response(200, json={"id": jid})
        if path == "/jobs" and method == "GET":
            ids = [i for i in (request.url.params.get("ids") or "").split(",") if i]
            return httpx2.Response(200, json=[self.jobs[i] for i in ids if i in self.jobs])
        if m := re.fullmatch(r"/jobs/([^/]+)/(video|file|ack|cancel)", path):
            jid, action = m.groups()
            if jid not in self.jobs:
                return httpx2.Response(404, json={"error": "Không có việc này."})
            if action == "video":
                if jid not in self.videos or self.types.get(jid) != "video/mp4":
                    return httpx2.Response(404, json={"error": "Việc chưa có video."})
                return httpx2.Response(
                    200, content=self.videos[jid], headers={"content-type": "video/mp4"}
                )
            if action == "file":
                if jid not in self.videos:
                    return httpx2.Response(404, json={"error": "Việc chưa có kết quả."})
                return httpx2.Response(
                    200, content=self.videos[jid], headers={"content-type": self.types[jid]}
                )
            if action == "ack":
                self.acked.append(jid)
                self.jobs.pop(jid)
                self.videos.pop(jid, None)
            else:
                self.jobs[jid]["status"] = "cancelled"
            return httpx2.Response(200, json={"ok": True})
        return httpx2.Response(404, json={"error": "Không có đường dẫn này."})
