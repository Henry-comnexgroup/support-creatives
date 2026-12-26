"""Settings read from SC_* environment variables (and .env when present).

`python -m app.config` validates them and exits non-zero with a readable message;
the container entrypoint runs it before anything else.
"""

import re
import secrets
import sys
from enum import StrEnum
from functools import lru_cache
from pathlib import Path

from cryptography.fernet import Fernet
from pydantic import Field, ValidationError, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

EXAMPLE_SECRET_KEY = "change-me-secret-key"  # noqa: S105 - placeholder that is rejected
EXAMPLE_ENCRYPTION_KEY = "change-me-encryption-key"
MIN_SECRET_KEY_LENGTH = 32
GENKEYS_HINT = "Tạo khóa mới bằng: python -m app.tools.genkeys"
EMAIL_FORMAT = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class Env(StrEnum):
    DEV = "dev"
    TEST = "test"
    PROD = "prod"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="SC_", env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    env: Env = Env.DEV
    secret_key: str = ""
    encryption_key: str = ""
    database_url: str = "sqlite:///./var/app.db"
    data_dir: Path = Path("./var")
    log_level: str = "INFO"
    session_days: int = Field(default=7, ge=1, le=90)
    admin_email: str = ""
    admin_password: str = Field(default="", repr=False)
    proxy_check_url: str = "https://api.ipify.org?format=json"
    proxy_check_timeout: float = Field(default=10, gt=0, le=60)
    proxy_check_concurrency: int = Field(default=20, ge=1, le=100)
    # antidetect-audit F2: Gmail accounts one proxy may carry (the user's rule, 2026-12-26)
    max_gmail_per_proxy: int = Field(default=2, ge=1, le=50)
    # D40 (N7): exit countries new profiles may get a proxy from, e.g. "US" or "US,CA"; "" = any
    proxy_exit_countries: str = ""
    geoip_db: str = ""
    browser_headed: bool = True  # D20: a window by default; 0 on machines with no display
    # D37: "window" | "stream" | "headless"; empty = from SC_BROWSER_HEADED (1 window, 0 headless)
    browser_display: str = ""
    browser_min_free_disk_mb: int = 1024
    browser_min_free_shm_mb: int = 256
    browser_launch_concurrency: int = 3
    browser_launch_timeout: float = 60
    sniff_max_body_kb: int = 1024
    sniff_max_file_mb: int = 200
    sniff_queue_max: int = 2000
    # muse-bridge (SPEC-muse-bridge.md): tool-muse is the second compose service; no token = no Muse
    tool_muse_url: str = "http://tool-muse:8766"
    tool_muse_token: str = Field(default="", repr=False)
    tool_muse_poll_seconds: float = Field(default=5, ge=1, le=60)
    # antidetect-audit F3: seconds between the starts of two password logins (the user: 60)
    login_min_gap_seconds: float = Field(default=60, ge=0, le=3600)
    # mcp (SPEC-mcp.md): how long a new MCP token lasts
    mcp_token_days: int = 90

    @property
    def display_mode(self) -> str:
        """How a profile's browser shows (D37): "window" on this machine's screen, "stream" on a
        virtual screen seen through the app, "headless" with screenshots only."""
        if mode := self.browser_display.strip().lower():
            return mode
        return "window" if self.browser_headed else "headless"

    @property
    def exit_countries(self) -> frozenset[str]:
        """SC_PROXY_EXIT_COUNTRIES as upper-case codes; empty = no rule (D40, N7)."""
        return frozenset(
            c.strip().upper() for c in self.proxy_exit_countries.split(",") if c.strip()
        )

    @model_validator(mode="after")
    def _require_valid_keys(self) -> "Settings":
        if self.env is Env.TEST:
            self.secret_key = self.secret_key or secrets.token_urlsafe(48)
            self.encryption_key = self.encryption_key or Fernet.generate_key().decode()

        problems = [*_secret_key_problems(self.secret_key)]
        problems += _encryption_key_problems(self.encryption_key)
        problems += _first_admin_problems(self.admin_email, self.admin_password)
        problems += _browser_problems(self)
        problems += _sniff_problems(self)
        problems += _mcp_problems(self)
        if problems:
            raise ValueError("; ".join(problems) + f". {GENKEYS_HINT}")
        return self


def _secret_key_problems(value: str) -> list[str]:
    if not value or value == EXAMPLE_SECRET_KEY:
        return ["SC_SECRET_KEY chưa được đặt (hoặc còn giá trị mẫu)"]
    if len(value) < MIN_SECRET_KEY_LENGTH:
        return [f"SC_SECRET_KEY phải dài ít nhất {MIN_SECRET_KEY_LENGTH} ký tự"]
    return []


def _encryption_key_problems(value: str) -> list[str]:
    if not value or value == EXAMPLE_ENCRYPTION_KEY:
        return ["SC_ENCRYPTION_KEY chưa được đặt (hoặc còn giá trị mẫu)"]
    try:
        Fernet(value.encode())
    except ValueError:
        return ["SC_ENCRYPTION_KEY không phải khóa Fernet hợp lệ"]
    return []


BROWSER_POSITIVE_NUMBERS = (
    "browser_min_free_disk_mb",
    "browser_min_free_shm_mb",
    "browser_launch_concurrency",
    "browser_launch_timeout",
)


BROWSER_DISPLAYS = ("window", "stream", "headless")  # D37


def _browser_problems(settings: "Settings") -> list[str]:
    problems = [
        f"SC_{name.upper()} phải là số dương"
        for name in BROWSER_POSITIVE_NUMBERS
        if getattr(settings, name) <= 0
    ]
    if settings.display_mode not in BROWSER_DISPLAYS:
        problems.append("SC_BROWSER_DISPLAY chỉ nhận window, stream hoặc headless")
    return problems


SNIFF_POSITIVE_NUMBERS = ("sniff_max_body_kb", "sniff_max_file_mb", "sniff_queue_max")


def _sniff_problems(settings: "Settings") -> list[str]:
    return [
        f"SC_{name.upper()} phải là số dương"
        for name in SNIFF_POSITIVE_NUMBERS
        if getattr(settings, name) <= 0
    ]


MCP_TOKEN_DAYS = (1, 365)


def _mcp_problems(settings: "Settings") -> list[str]:
    low, high = MCP_TOKEN_DAYS
    if not low <= settings.mcp_token_days <= high:
        return [f"SC_MCP_TOKEN_DAYS phải từ {low} đến {high}"]
    return []


def _first_admin_problems(email: str, password: str) -> list[str]:
    if not email and not password:
        return []
    if not email or not password:
        return ["SC_ADMIN_EMAIL và SC_ADMIN_PASSWORD phải được đặt cùng nhau"]
    problems = []
    if not EMAIL_FORMAT.match(email.strip()):
        problems.append("SC_ADMIN_EMAIL không phải email hợp lệ")
    if not 10 <= len(password) <= 128:
        problems.append("SC_ADMIN_PASSWORD phải dài từ 10 đến 128 ký tự")
    elif password.strip().lower() == email.strip().lower():
        problems.append("SC_ADMIN_PASSWORD không được trùng SC_ADMIN_EMAIL")
    return problems


@lru_cache
def get_settings() -> Settings:
    return Settings()


def check(env_file: str | None = ".env") -> int:
    """Validate settings; print the problems to stderr. Returns a process exit code."""
    try:
        Settings(_env_file=env_file)
    except ValidationError as error:
        for detail in error.errors():
            message = detail["msg"].removeprefix("Value error, ")
            print(f"Cấu hình sai: {message}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(check())
