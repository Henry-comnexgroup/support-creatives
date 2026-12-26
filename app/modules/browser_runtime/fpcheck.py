"""What a page sees of a profile's fingerprint (antidetect-audit F0).

`PROBE` runs in a blank tab of the profile's browser and reads what a site could read: the canvas
(drawn twice the same way), WebGL's vendor and renderer, the navigator, the screen, the time zone
and the languages. Stock Firefox draws the same canvas twice the same way; a browser that returns
random readback (Camoucat's canvas noise) does not, and sites can tell. Nothing here goes to the
network.

The probe runs in about:blank on purpose: on a site, stock Firefox 159's baseline fingerprinting
protection keys the canvas per session and per site, so it differs from one launch to the next for
every Firefox user. about:blank has no site, so a change across launches there is not Firefox's.
"""

import contextlib
import hashlib
import logging
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

LAUNCHER_LOGGER = "app.modules.browser_runtime.launcher"
LEAK_PREFIX = "Camoucat LeakWarning: "
MAX_WARNING = 160
BLANK = "about:blank"

PROBE = """() => {
  const draw = () => {
    const canvas = document.createElement('canvas');
    canvas.width = 240;
    canvas.height = 60;
    const ctx = canvas.getContext('2d');
    ctx.textBaseline = 'top';
    ctx.font = '16px Arial';
    ctx.fillStyle = '#f60';
    ctx.fillRect(100, 1, 62, 20);
    ctx.fillStyle = '#069';
    ctx.fillText('Cwm fjordbank glyphs vext quiz', 2, 15);
    ctx.fillStyle = 'rgba(102, 204, 0, 0.7)';
    ctx.fillText('Cwm fjordbank glyphs vext quiz', 4, 17);
    return canvas.toDataURL();
  };
  const gl = document.createElement('canvas').getContext('webgl');
  const info = gl && gl.getExtension('WEBGL_debug_renderer_info');
  const webgl = gl ? {
    vendor: gl.getParameter(info ? info.UNMASKED_VENDOR_WEBGL : gl.VENDOR),
    renderer: gl.getParameter(info ? info.UNMASKED_RENDERER_WEBGL : gl.RENDERER),
  } : null;
  return {
    canvas: [draw(), draw()],
    webgl,
    navigator: {
      userAgent: navigator.userAgent,
      platform: navigator.platform,
      hardwareConcurrency: navigator.hardwareConcurrency,
      webdriver: navigator.webdriver,
    },
    screen: {
      width: screen.width,
      height: screen.height,
      availWidth: screen.availWidth,
      availHeight: screen.availHeight,
      devicePixelRatio: window.devicePixelRatio,
    },
    timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
    languages: Array.from(navigator.languages || []),
  };
}"""


def digest(data_url: str) -> str:
    """A short SHA-256 of a canvas image: enough to compare two reads."""
    return hashlib.sha256(data_url.encode()).hexdigest()[:16]


def summarize(raw: dict[str, Any]) -> dict[str, Any]:
    """One launch: the probe's result with the canvas images replaced by their hashes."""
    hashes = [digest(str(image)) for image in raw.get("canvas") or []]
    summary = {key: value for key, value in raw.items() if key != "canvas"}
    summary["canvas"] = hashes
    summary["canvas_stable"] = len(hashes) > 1 and len(set(hashes)) == 1
    return summary


def _short(text: str) -> str:
    line = " ".join(text.split())
    return line if len(line) <= MAX_WARNING else line[: MAX_WARNING - 1] + "…"


def report(probes: list[dict[str, Any]], warnings: list[str], pages: list[str]) -> dict[str, Any]:
    """The JSON `fpcheck` prints: each launch, whether the canvas held still, what Camoucat warned
    about while opening, and the tabs the browser opened with (an old muse.ai tab shows here)."""
    launches = [summarize(raw) for raw in probes]
    result: dict[str, Any] = {
        "canvas_stable": bool(launches) and all(item["canvas_stable"] for item in launches),
        "leak_warnings": list(dict.fromkeys(_short(text) for text in warnings)),
        "pages_at_open": list(pages),
        "launches": launches,
    }
    if len(launches) > 1:
        firsts = {item["canvas"][0] if item["canvas"] else None for item in launches}
        result["canvas_same_across_launches"] = len(firsts) == 1 and None not in firsts
    return result


class _LeakWarnings(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=logging.WARNING)
        self.caught: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        message = record.getMessage()
        if message.startswith(LEAK_PREFIX):
            self.caught.append(message[len(LEAK_PREFIX) :])


@contextlib.contextmanager
def capture_leak_warnings() -> Iterator[list[str]]:
    """The LeakWarnings `CamoucatLauncher.launch` logs while the block runs."""
    handler = _LeakWarnings()
    logger = logging.getLogger(LAUNCHER_LOGGER)
    logger.addHandler(handler)
    try:
        yield handler.caught
    finally:
        logger.removeHandler(handler)


@dataclass(frozen=True, slots=True)
class ProbeResult:
    raw: dict[str, Any]
    pages: list[str]  # the urls of the tabs that were open before the probe's own


async def run_probe(context: Any, url: str = BLANK) -> ProbeResult:
    """A `submit_on` action: note the open tabs, probe in a tab of its own, close that tab."""
    pages = [page.url for page in context.pages]
    page = await context.new_page()
    try:
        if url != BLANK or page.url != BLANK:
            await page.goto(url)
        raw = await page.evaluate(PROBE)
    finally:
        await page.close()
    return ProbeResult(raw=raw, pages=pages)
