"""The image makes a real fingerprint offline: Camoucat's model is baked in by `camoucat fetch`."""

import pytest

from app.modules.profiles import fingerprint

pytestmark = pytest.mark.linux


@pytest.mark.parametrize(
    ("os", "marker"), [("windows", "Windows NT"), ("linux", "Linux"), ("macos", "Mac")]
)
def test_a_real_fingerprint_is_made_for_each_system_without_network(os: str, marker: str) -> None:
    fp = fingerprint.generate(os)
    summary = fingerprint.summarize(fp)

    assert marker in summary.user_agent
    assert summary.screen_width is not None and summary.screen_width <= fingerprint.MAX_WIDTH
    assert summary.screen_height is not None and summary.screen_height <= fingerprint.MAX_HEIGHT
    assert summary.cpu_cores and summary.gpu_renderer
    assert fingerprint.unpack(fingerprint.pack(fp)) == fp
    assert len(fingerprint.pack(fp)) < 60_000
