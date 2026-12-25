"""Fake Playwright objects: enough of a context, request and response for SniffSession."""

from collections.abc import Callable
from typing import Any


class FakeResponse:
    def __init__(
        self,
        request: "FakeRequest",
        status: int = 200,
        headers: dict[str, str] | None = None,
        body: bytes | None = b"",
    ) -> None:
        self.request = request
        self.status = status
        self.status_text = "OK" if status == 200 else ""
        self.headers = headers or {}
        self._body = body

    async def all_headers(self) -> dict[str, str]:
        return self.headers

    async def body(self) -> bytes:
        if self._body is None:
            raise RuntimeError("Response body is unavailable for redirect responses")
        return self._body


class FakeRequest:
    def __init__(
        self,
        url: str,
        method: str = "GET",
        resource_type: str = "fetch",
        headers: dict[str, str] | None = None,
        post_data: bytes | None = None,
        redirected_from: "FakeRequest | None" = None,
        failure: str | None = None,
    ) -> None:
        self.url = url
        self.method = method
        self.resource_type = resource_type
        self.headers = headers or {}
        self.post_data_buffer = post_data
        self.redirected_from = redirected_from
        self.failure = failure
        self.frame = type("Frame", (), {"url": "https://x.com/"})()
        self.response_obj: FakeResponse | None = None

    async def all_headers(self) -> dict[str, str]:
        return self.headers

    async def response(self) -> FakeResponse | None:
        return self.response_obj


class FakePage:
    def __init__(self) -> None:
        self.handlers: dict[str, list[Callable[..., None]]] = {}

    def on(self, event: str, handler: Callable[..., None]) -> None:
        self.handlers.setdefault(event, []).append(handler)

    def remove_listener(self, event: str, handler: Callable[..., None]) -> None:
        self.handlers[event].remove(handler)

    def emit(self, event: str, payload: Any) -> None:
        for handler in list(self.handlers.get(event, [])):
            handler(payload)

    def listener_count(self) -> int:
        return sum(len(v) for v in self.handlers.values())


class FakeContext:
    def __init__(self) -> None:
        self.handlers: dict[str, list[Callable[..., None]]] = {}
        self.pages: list[FakePage] = []

    def new_page(self) -> FakePage:
        page = FakePage()
        self.pages.append(page)
        self.emit("page", page)
        return page

    def on(self, event: str, handler: Callable[..., None]) -> None:
        self.handlers.setdefault(event, []).append(handler)

    def remove_listener(self, event: str, handler: Callable[..., None]) -> None:
        self.handlers[event].remove(handler)

    def emit(self, event: str, payload: Any) -> None:
        for handler in list(self.handlers.get(event, [])):
            handler(payload)

    def listener_count(self) -> int:
        return sum(len(v) for v in self.handlers.values())

    # a whole request in the order Playwright reports it
    def simple(self, request: FakeRequest, response: FakeResponse | None) -> None:
        self.emit("request", request)
        if response is not None:
            request.response_obj = response
            self.emit("response", response)
            self.emit("requestfinished", request)
        else:
            self.emit("requestfailed", request)
