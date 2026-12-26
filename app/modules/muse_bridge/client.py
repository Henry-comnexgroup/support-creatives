"""HTTP client for tool-muse (SPEC-tool-muse.md, "API"). No state; never logs token or images."""

from typing import Any, BinaryIO

import httpx2

TIMEOUT = 15.0
JOB_TIMEOUT = 60.0  # POST /jobs carries up to 9 images as data URLs
VIDEO_TIMEOUT = 300.0


class ToolMuseError(RuntimeError):
    """kind: unreachable | auth | bad_request | not_found | server. The text is for the user."""

    def __init__(self, kind: str, text: str) -> None:
        super().__init__(text)
        self.kind = kind


class AccountRestingError(ToolMuseError):
    """409 from POST /jobs: the account rests; `info` carries errorKind and the limit fields."""

    def __init__(self, info: dict[str, Any]) -> None:
        super().__init__("resting", str(info.get("error") or "Nick đang nghỉ"))
        self.info = info


class ToolMuseClient:
    def __init__(
        self, base_url: str, token: str, *, transport: httpx2.BaseTransport | None = None
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._client = httpx2.Client(
            base_url=self.base_url,
            headers={"Authorization": f"Bearer {token}"},
            timeout=TIMEOUT,
            transport=transport,
            trust_env=False,
        )

    def close(self) -> None:
        self._client.close()

    # ------------------------------------------------------------------ requests
    def _call(self, method: str, path: str, *, timeout: float = TIMEOUT, **kwargs: Any) -> Any:
        try:
            response = self._client.request(method, path, timeout=timeout, **kwargs)
        except httpx2.HTTPError:  # the error text may carry the URL only, never the token
            raise ToolMuseError(
                "unreachable", f"Không kết nối được tool-muse ở {self.base_url}"
            ) from None
        if response.status_code == 409:
            raise AccountRestingError(_json(response))
        if response.status_code == 401:
            raise ToolMuseError("auth", "Token tool-muse không khớp (SC_TOOL_MUSE_TOKEN)")
        if response.status_code >= 400:
            kind = {400: "bad_request", 404: "not_found"}.get(response.status_code, "server")
            reason = str(_json(response).get("error") or f"HTTP {response.status_code}")
            raise ToolMuseError(kind, f"tool-muse báo lỗi: {reason}"[:500])
        return _json(response)

    def health(self) -> dict[str, Any]:
        return self._call("GET", "/health")

    def put_account(
        self,
        account_id: str,
        name: str,
        cookies: list[dict],
        proxy: str,
        *,
        timezone: str | None = None,
        locale: str | None = None,
    ) -> dict:
        """`timezone` and `locale` (antidetect-audit F4): the place the profile's Firefox shows,
        so tool-muse's Chrome shows the same; left out when unknown."""
        body: dict[str, Any] = {"name": name, "cookies": cookies, "proxy": proxy}
        if timezone:
            body["timezone"] = timezone
        if locale:
            body["locale"] = locale
        return self._call("PUT", f"/accounts/{account_id}", json=body)

    def account(self, account_id: str) -> dict[str, Any]:
        return self._call("GET", f"/accounts/{account_id}")

    def submit(
        self,
        account_id: str,
        prompt: str,
        images: list[str],
        *,
        ratio: str,
        ref: str,
        kind: str = "video",
        duration: int | None = None,
        recheck: str | None = None,
    ) -> str:
        """A video job (with its duration) or an image job (D36: no duration).

        `recheck` (D41): the muse.ai thread of an earlier job; tool-muse only looks there and takes
        the video it holds."""
        body: dict[str, Any] = {
            "account_id": account_id,
            "prompt": prompt,
            "images": images,
            "ratio": ratio,
            "ref": ref,
            "kind": kind,
        }
        if kind == "video":
            body["duration"] = duration
        if recheck:
            body["recheck"] = recheck
        return str(self._call("POST", "/jobs", json=body, timeout=JOB_TIMEOUT)["id"])

    def jobs(self, ids: list[str]) -> list[dict[str, Any]]:
        if not ids:
            return []
        return list(self._call("GET", "/jobs", params={"ids": ",".join(ids)}))

    def download(self, job_id: str, out: BinaryIO) -> str:
        """Writes the job's result (video or image) to out; returns its Content-Type."""
        try:
            with self._client.stream("GET", f"/jobs/{job_id}/file", timeout=VIDEO_TIMEOUT) as r:
                if r.status_code != 200:
                    raise ToolMuseError("not_found", "tool-muse chưa có kết quả của việc này")
                for chunk in r.iter_bytes():
                    out.write(chunk)
                return r.headers.get("content-type", "").split(";")[0].strip()
        except httpx2.HTTPError:
            raise ToolMuseError(
                "unreachable", f"Không kết nối được tool-muse ở {self.base_url}"
            ) from None

    def ack(self, job_id: str) -> None:
        self._call("POST", f"/jobs/{job_id}/ack", json={})

    def cancel(self, job_id: str) -> None:
        self._call("POST", f"/jobs/{job_id}/cancel", json={})


def _json(response: httpx2.Response) -> Any:
    try:
        return response.json()
    except ValueError:
        return {}
