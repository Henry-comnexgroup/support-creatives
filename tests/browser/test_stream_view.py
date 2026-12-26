"""D37: the stream view loads noVNC in a real browser and says so when the stream is gone."""

import socket
from collections.abc import Callable, Iterator
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from playwright.sync_api import Page, expect

from tests.integration.profiles.conftest import add_profile

pytestmark = pytest.mark.browser


@pytest.fixture
def dead_stream(live_app: FastAPI) -> Iterator[int]:
    """A profile whose stream port answers nothing: the socket is accepted, x11vnc is not there."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        closed_port = probe.getsockname()[1]
    with live_app.state.sessionmaker() as db:
        pid = add_profile(db, f"Luồng {closed_port}").id
    before = getattr(live_app.state, "browser_runtime", None)
    live_app.state.browser_runtime = SimpleNamespace(
        stream_port=lambda profile_id: closed_port if profile_id == pid else None,
        status=lambda _pid: None,
        running_ids=set,
    )
    yield pid
    if before is None:
        del live_app.state.browser_runtime
    else:
        live_app.state.browser_runtime = before


def test_the_view_loads_novnc_and_offers_to_reconnect_when_the_stream_is_gone(
    page_as: Callable[..., Page], dead_stream: int
) -> None:
    page = page_as("admin")
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))

    page.goto(f"/browser/{dead_stream}/view")

    status = page.locator("#sv-status")
    expect(status).to_have_attribute("data-state", "disconnected", timeout=10_000)
    expect(status).to_have_text("Trình duyệt đã tắt hoặc mất kết nối")
    expect(page.get_by_role("button", name="Kết nối lại")).to_be_visible()
    assert errors == []  # the noVNC modules loaded and ran
