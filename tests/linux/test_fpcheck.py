"""antidetect-audit T2: the fingerprint probe on real Camoucat (no network: only 127.0.0.1)."""

from pathlib import Path
from typing import Any

import pytest

from app.modules.browser_runtime import fpcheck
from app.modules.browser_runtime.launcher import CamoucatLauncher
from app.modules.browser_runtime.options import camoucat_options
from app.modules.profiles import fingerprint
from tests.linux.test_browser_runtime import page_server, run, settings
from tests.support import proxies
from tests.support.browser import FakeLaunchSpec

pytestmark = pytest.mark.linux

NOISE = "Canvas and WebGL readback return random data"


def make_spec(tmp_path: Path, os: str) -> FakeLaunchSpec:
    fp = fingerprint.unpack(fingerprint.pack(fingerprint.generate(os)))
    return FakeLaunchSpec(fingerprint=fp, data_dir=tmp_path / os)


def probe_twice(tmp_path: Path, os: str, *, on_site: bool = False) -> dict[str, Any]:
    """Open the same profile twice, probe each time, and report as `fpcheck` does: in about:blank
    by default, or on a page of a local site (`on_site`)."""
    spec = make_spec(tmp_path, os)
    options = camoucat_options(spec, proxies.GEOIP_KNOWN_IP, settings())
    probes: list[dict[str, Any]] = []
    with page_server() as (site, _seen), fpcheck.capture_leak_warnings() as warnings:
        url = f"http://127.0.0.1:{site}/" if on_site else fpcheck.BLANK

        async def scenario(launcher: CamoucatLauncher) -> None:
            handle = await launcher.launch(options)
            try:
                probes.append((await fpcheck.run_probe(handle.context, url)).raw)
            finally:
                await handle.close()

        run(scenario)
        run(scenario)
        return fpcheck.report(probes, list(warnings), [])


@pytest.mark.parametrize("os", ["linux", "windows"])
def test_the_probe_reads_every_field_and_the_canvas_holds_still_unless_camoucat_adds_noise(
    tmp_path: Path, os: str
) -> None:
    report = probe_twice(tmp_path, os)

    first = report["launches"][0]
    assert first["webgl"] and first["webgl"]["renderer"]
    assert first["navigator"]["userAgent"] and first["navigator"]["webdriver"] is False
    assert first["screen"]["width"] > 0
    assert first["timezone"] and first["languages"]
    noisy = any(text.startswith(NOISE) for text in report["leak_warnings"])
    # the probe measures what Camoucat says: noise on means the two reads differ, off means not
    assert report["canvas_stable"] is (not noisy)
    if not noisy:
        assert report["canvas_same_across_launches"] is True


def test_a_windows_identity_on_this_linux_machine_gets_canvas_noise(tmp_path: Path) -> None:
    report = probe_twice(tmp_path, "windows")

    assert any(text.startswith(NOISE) for text in report["leak_warnings"])
    assert report["canvas_stable"] is False


def test_a_linux_identity_keeps_stock_canvas_on_this_machine(tmp_path: Path) -> None:
    """antidetect-audit T6 (choice B): this container draws with llvmpipe (spike S1), which
    Camoucat has no record of; the launch still asks for stock canvas, so the canvas holds still."""
    report = probe_twice(tmp_path, "linux")

    assert not any(text.startswith(NOISE) for text in report["leak_warnings"])
    assert report["canvas_stable"] is True
    assert report["canvas_same_across_launches"] is True


def test_on_a_site_a_linux_identity_holds_its_canvas_for_the_whole_launch(tmp_path: Path) -> None:
    """Stock Firefox 159's baseline fingerprinting protection keys the canvas per session and per
    site, so on a site it may differ from one launch to the next, as for every Firefox user (found
    2026-12-26: off with `privacy.baselineFingerprintingProtection=false`). Within a launch it holds
    still, unlike Camoucat's noise, which changes on every read."""
    report = probe_twice(tmp_path, "linux", on_site=True)

    assert not any(text.startswith(NOISE) for text in report["leak_warnings"])
    assert report["canvas_stable"] is True
