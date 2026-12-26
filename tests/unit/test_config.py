import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from app.config import EXAMPLE_ENCRYPTION_KEY, EXAMPLE_SECRET_KEY, Env, Settings
from app.tools import genkeys

GOOD_SECRET = "s" * 48
GOOD_FERNET = Fernet.generate_key().decode()


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("SC_ENV", "SC_SECRET_KEY", "SC_ENCRYPTION_KEY", "SC_DATABASE_URL", "SC_DATA_DIR"):
        monkeypatch.delenv(name, raising=False)


def make(**values: object) -> Settings:
    return Settings(_env_file=None, **values)


@pytest.mark.parametrize("env", ["dev", "prod"])
def test_missing_keys_are_named(env: str) -> None:
    with pytest.raises(ValidationError) as error:
        make(env=env)

    assert "SC_SECRET_KEY" in str(error.value)
    assert "SC_ENCRYPTION_KEY" in str(error.value)


def test_example_values_are_rejected() -> None:
    with pytest.raises(ValidationError) as error:
        make(env="prod", secret_key=EXAMPLE_SECRET_KEY, encryption_key=EXAMPLE_ENCRYPTION_KEY)

    assert "SC_SECRET_KEY" in str(error.value)
    assert "SC_ENCRYPTION_KEY" in str(error.value)


def test_short_secret_key_is_rejected() -> None:
    with pytest.raises(ValidationError) as error:
        make(env="prod", secret_key="short", encryption_key=GOOD_FERNET)

    assert "SC_SECRET_KEY" in str(error.value)
    assert "SC_ENCRYPTION_KEY" not in str(error.value)


def test_invalid_fernet_key_is_rejected() -> None:
    with pytest.raises(ValidationError) as error:
        make(env="prod", secret_key=GOOD_SECRET, encryption_key="not-a-fernet-key")

    assert "SC_ENCRYPTION_KEY" in str(error.value)
    assert "SC_SECRET_KEY" not in str(error.value)


def test_valid_keys_are_accepted() -> None:
    settings = make(env="prod", secret_key=GOOD_SECRET, encryption_key=GOOD_FERNET)

    assert settings.env is Env.PROD


def test_test_env_generates_temporary_keys() -> None:
    settings = make(env="test")

    assert len(settings.secret_key) >= 32
    Fernet(settings.encryption_key.encode())


def test_values_come_from_sc_environment_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SC_ENV", "prod")
    monkeypatch.setenv("SC_SECRET_KEY", GOOD_SECRET)
    monkeypatch.setenv("SC_ENCRYPTION_KEY", GOOD_FERNET)
    monkeypatch.setenv("SC_DATA_DIR", "/data")

    settings = make()

    assert settings.env is Env.PROD
    assert settings.data_dir.as_posix() == "/data"


def test_genkeys_prints_keys_that_settings_accept(capsys: pytest.CaptureFixture[str]) -> None:
    genkeys.main()

    lines = dict(line.split("=", 1) for line in capsys.readouterr().out.strip().splitlines())
    settings = make(
        env="prod", secret_key=lines["SC_SECRET_KEY"], encryption_key=lines["SC_ENCRYPTION_KEY"]
    )

    assert settings.secret_key == lines["SC_SECRET_KEY"]
    assert len(lines["SC_TOOL_MUSE_TOKEN"]) >= 16  # tool-muse đòi ít nhất 16 ký tự


def test_check_reports_problems_and_exit_code(capsys: pytest.CaptureFixture[str]) -> None:
    from app.config import check

    assert check(env_file=None) == 1
    err = capsys.readouterr().err
    assert err.startswith("Cấu hình sai: SC_SECRET_KEY")
    assert "Value error" not in err


@pytest.mark.parametrize(
    "name",
    [
        "browser_min_free_disk_mb",
        "browser_min_free_shm_mb",
        "browser_launch_concurrency",
        "browser_launch_timeout",
    ],
)
@pytest.mark.parametrize("value", [-1, 0])
def test_browser_numbers_must_be_positive_and_name_the_variable(name: str, value: int) -> None:
    with pytest.raises(ValidationError) as error:
        make(env="test", **{name: value})

    assert f"SC_{name.upper()}" in str(error.value)


def test_browser_headed_can_be_turned_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SC_BROWSER_HEADED", "0")

    assert make(env="test").browser_headed is False


def test_browser_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("SC_BROWSER_HEADED", raising=False)
    settings = make(env="test")

    assert settings.browser_headed is True  # D20: a window by default
    assert settings.browser_min_free_disk_mb == 1024
    assert settings.browser_min_free_shm_mb == 256
    assert settings.browser_launch_concurrency == 3
    assert settings.browser_launch_timeout == 60


def test_old_ram_threshold_variable_is_ignored(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SC_BROWSER_MIN_FREE_MB", "999999")

    settings = make(env="test")

    assert not hasattr(settings, "browser_min_free_mb")


@pytest.mark.parametrize("name", ["sniff_max_body_kb", "sniff_max_file_mb", "sniff_queue_max"])
@pytest.mark.parametrize("value", [-1, 0])
def test_sniff_numbers_must_be_positive_and_name_the_variable(name: str, value: int) -> None:
    with pytest.raises(ValidationError) as error:
        make(env="test", **{name: value})

    assert f"SC_{name.upper()}" in str(error.value)


def test_sniff_defaults() -> None:
    settings = make(env="test")

    assert settings.sniff_max_body_kb == 1024
    assert settings.sniff_max_file_mb == 200
    assert settings.sniff_queue_max == 2000


def test_mcp_token_days_default_to_90() -> None:
    assert make(env="test").mcp_token_days == 90


@pytest.mark.parametrize("value", [0, 366])
def test_mcp_token_days_out_of_range_name_the_variable(value: int) -> None:
    with pytest.raises(ValidationError) as error:
        make(env="test", mcp_token_days=value)

    assert "SC_MCP_TOKEN_DAYS phải từ 1 đến 365" in str(error.value)


# ----- D37: SC_BROWSER_DISPLAY -----


@pytest.mark.parametrize(
    ("values", "mode"),
    [
        ({}, "window"),  # SC_BROWSER_HEADED defaults to 1
        ({"browser_headed": False}, "headless"),
        ({"browser_display": "stream"}, "stream"),
        ({"browser_display": " Stream ", "browser_headed": False}, "stream"),
        ({"browser_display": "headless"}, "headless"),
        ({"browser_display": "window", "browser_headed": False}, "window"),
    ],
)
def test_display_mode_comes_from_sc_browser_display_or_headed(
    monkeypatch: pytest.MonkeyPatch, values: dict, mode: str
) -> None:
    monkeypatch.delenv("SC_BROWSER_HEADED", raising=False)
    monkeypatch.delenv("SC_BROWSER_DISPLAY", raising=False)

    assert make(env="test", **values).display_mode == mode


def test_an_unknown_display_mode_is_refused_by_name(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SC_BROWSER_DISPLAY", "vnc")

    with pytest.raises(ValidationError) as error:
        make(env="test")

    assert "SC_BROWSER_DISPLAY chỉ nhận window, stream hoặc headless" in str(error.value)


def test_proxy_exit_countries_read_as_upper_case_codes(monkeypatch: pytest.MonkeyPatch) -> None:
    """D40 (N7): SC_PROXY_EXIT_COUNTRIES=" us, ua ,," → {"US", "UA"}; empty → no rule."""
    assert make(env="test").exit_countries == frozenset()
    monkeypatch.setenv("SC_PROXY_EXIT_COUNTRIES", " us, ua ,,")
    assert make(env="test").exit_countries == frozenset({"US", "UA"})
