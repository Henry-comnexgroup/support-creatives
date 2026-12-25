import pytest

from tool_muse.config import ConfigError, load_config

TOKEN = "t" * 32


def test_defaults():
    cfg = load_config({"SC_TOOL_MUSE_TOKEN": TOKEN})
    assert (cfg.host, cfg.port, cfg.parallel, cfg.browser) == ("127.0.0.1", 8766, 1, "chrome")
    assert cfg.engine_cfg() == {"museParallel": 1, "browser": "chrome", "headless": True, "hiddenMode": "offscreen"}


ALL_INTERFACES = "0.0.0.0"  # noqa: S104 — như trong image (chỉ mạng compose thấy, không mở cổng ra máy)


def test_values_from_the_environment():
    env = {
        "SC_TOOL_MUSE_TOKEN": TOKEN,
        "TOOL_MUSE_HOST": ALL_INTERFACES,
        "TOOL_MUSE_PORT": "9000",
        "TOOL_MUSE_PARALLEL": "2",
        "TOOL_MUSE_BROWSER": "Chromium",
    }
    cfg = load_config(env)
    assert (cfg.host, cfg.port, cfg.parallel, cfg.browser) == (ALL_INTERFACES, 9000, 2, "chromium")


@pytest.mark.parametrize(
    ("env", "message"),
    [
        ({}, "Thiếu SC_TOOL_MUSE_TOKEN"),
        ({"SC_TOOL_MUSE_TOKEN": "short"}, "ít nhất 16"),
        ({"SC_TOOL_MUSE_TOKEN": TOKEN, "TOOL_MUSE_PORT": "abc"}, "TOOL_MUSE_PORT"),
        ({"SC_TOOL_MUSE_TOKEN": TOKEN, "TOOL_MUSE_PARALLEL": "0"}, "TOOL_MUSE_PARALLEL"),
        ({"SC_TOOL_MUSE_TOKEN": TOKEN, "TOOL_MUSE_BROWSER": "firefox"}, "TOOL_MUSE_BROWSER"),
    ],
)
def test_bad_config_stops_with_the_reason(env, message):
    with pytest.raises(ConfigError, match=message):
        load_config(env)
