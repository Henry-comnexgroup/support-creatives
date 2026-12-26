"""antidetect-audit T2: what a page sees of a profile's fingerprint, summed up (no browser)."""

import asyncio
import hashlib
import logging
from typing import Any

from app.modules.browser_runtime import fpcheck

LAUNCHER_LOGGER = "app.modules.browser_runtime.launcher"


def raw(*canvas: str, **extra: Any) -> dict[str, Any]:
    probe: dict[str, Any] = {
        "canvas": list(canvas),
        "webgl": {"vendor": "Intel", "renderer": "Intel(R) HD Graphics 400, or similar"},
        "navigator": {"userAgent": "UA", "platform": "Linux x86_64", "webdriver": False},
        "screen": {"width": 1920, "height": 1080},
        "timezone": "America/New_York",
        "languages": ["en-US", "en"],
    }
    probe.update(extra)
    return probe


def test_summary_hashes_the_canvas_and_says_whether_the_two_reads_match() -> None:
    stable = fpcheck.summarize(raw("data:a", "data:a"))
    noisy = fpcheck.summarize(raw("data:a", "data:b"))

    assert stable["canvas"] == [fpcheck.digest("data:a")] * 2
    assert stable["canvas_stable"] is True
    assert noisy["canvas_stable"] is False
    assert "data:a" not in str(stable)  # only hashes, the image itself stays out
    assert stable["webgl"]["renderer"] == "Intel(R) HD Graphics 400, or similar"
    assert stable["timezone"] == "America/New_York"


def test_digest_is_a_short_sha256() -> None:
    assert fpcheck.digest("data:a") == hashlib.sha256(b"data:a").hexdigest()[:16]


def test_report_of_one_launch_has_no_comparison_across_launches() -> None:
    report = fpcheck.report([raw("data:a", "data:a")], warnings=[], pages=["about:blank"])

    assert report["canvas_stable"] is True
    assert "canvas_same_across_launches" not in report
    assert report["pages_at_open"] == ["about:blank"]
    assert report["leak_warnings"] == []


def test_report_of_two_launches_compares_the_canvas_across_them() -> None:
    same = fpcheck.report([raw("data:a", "data:a"), raw("data:a", "data:a")], [], [])
    other = fpcheck.report([raw("data:a", "data:a"), raw("data:c", "data:c")], [], [])

    assert same["canvas_same_across_launches"] is True
    assert other["canvas_same_across_launches"] is False
    assert other["canvas_stable"] is True  # each launch alone is stable


def test_report_is_unstable_when_any_launch_is() -> None:
    report = fpcheck.report([raw("data:a", "data:a"), raw("data:a", "data:b")], [], [])

    assert report["canvas_stable"] is False


def test_report_keeps_each_leak_warning_once_and_short() -> None:
    long = "Canvas and WebGL readback return random data. " + "x" * 500
    report = fpcheck.report([raw("data:a", "data:a")], [long, long, "Other."], [])

    assert len(report["leak_warnings"]) == 2
    assert all(len(text) <= fpcheck.MAX_WARNING for text in report["leak_warnings"])
    assert report["leak_warnings"][0].startswith("Canvas and WebGL readback")


def test_capture_collects_what_the_launcher_logs_as_a_leak_warning() -> None:
    logger = logging.getLogger(LAUNCHER_LOGGER)
    with fpcheck.capture_leak_warnings() as caught:
        logger.warning("Camoucat LeakWarning: %s", "Canvas noise is on.")
        logger.warning("Something else")
    logger.warning("Camoucat LeakWarning: %s", "after the block")

    assert caught == ["Canvas noise is on."]


class _Page:
    def __init__(self, result: dict[str, Any]) -> None:
        self.result = result
        self.url = "about:blank"
        self.evaluated: list[str] = []
        self.closed = False

    async def goto(self, url: str, **_: object) -> None:
        self.url = url

    async def evaluate(self, script: str) -> dict[str, Any]:
        self.evaluated.append(script)
        return self.result

    async def close(self) -> None:
        self.closed = True


class _Context:
    def __init__(self, result: dict[str, Any]) -> None:
        self.pages: list[Any] = [_Page({})]
        self.pages[0].url = "https://muse.ai/"
        self.result = result

    async def new_page(self) -> _Page:
        page = _Page(self.result)
        self.pages.append(page)
        return page


def test_run_probe_reads_the_open_tabs_then_probes_in_a_blank_tab_of_its_own() -> None:
    context = _Context(raw("data:a", "data:a"))

    result = asyncio.run(fpcheck.run_probe(context))

    probe_page = context.pages[1]
    assert result.pages == ["https://muse.ai/"]
    assert result.raw["canvas"] == ["data:a", "data:a"]
    assert probe_page.evaluated == [fpcheck.PROBE]
    assert probe_page.url == "about:blank"
    assert probe_page.closed is True
