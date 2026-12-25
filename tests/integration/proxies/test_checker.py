import asyncio
from urllib.parse import quote

import pytest

from app.modules.proxies.checker import CheckResult, check
from tests.integration.proxies.conftest import CREDENTIALS
from tests.support import proxies as servers

USER, PASSWORD = (quote(part, safe="") for part in CREDENTIALS)


class FakeGeoIP:
    def country_of(self, ip: str) -> str | None:
        return "VN" if ip == servers.FAKE_EXIT_IP else None


def run(proxy_url: str, url: str, timeout: float = 5) -> CheckResult:
    return asyncio.run(check(proxy_url, url=url, timeout=timeout, geoip=FakeGeoIP()))


def test_through_an_http_proxy(ip_url: str, http_proxy_port: int) -> None:
    result = run(f"http://127.0.0.1:{http_proxy_port}", f"{ip_url}/ip")

    assert result.ok, result.error
    assert result.exit_ip == servers.FAKE_EXIT_IP
    assert result.country_code == "VN"
    assert result.latency_ms is not None and result.latency_ms >= 0


def test_through_an_http_proxy_with_a_login(ip_url: str, http_proxy_auth_port: int) -> None:
    result = run(f"http://{USER}:{PASSWORD}@127.0.0.1:{http_proxy_auth_port}", f"{ip_url}/ip")

    assert result.ok, result.error


def test_wrong_http_proxy_login_is_reported(ip_url: str, http_proxy_auth_port: int) -> None:
    result = run(f"http://{USER}:sai@127.0.0.1:{http_proxy_auth_port}", f"{ip_url}/ip")

    assert not result.ok
    assert result.error == "Sai tên đăng nhập hoặc mật khẩu proxy (407)"


@pytest.mark.parametrize("with_login", [False, True])
def test_through_a_socks5_proxy(
    ip_url: str, socks_port: int, socks_auth_port: int, with_login: bool
) -> None:
    proxy = (
        f"socks5://{USER}:{PASSWORD}@127.0.0.1:{socks_auth_port}"
        if with_login
        else f"socks5://127.0.0.1:{socks_port}"
    )

    result = run(proxy, f"{ip_url}/ip")

    assert result.ok, result.error
    assert result.exit_ip == servers.FAKE_EXIT_IP


def test_wrong_socks5_login_is_reported(ip_url: str, socks_auth_port: int) -> None:
    result = run(f"socks5://{USER}:sai@127.0.0.1:{socks_auth_port}", f"{ip_url}/ip")

    assert result.error == "Sai tên đăng nhập hoặc mật khẩu proxy"


def test_unreachable_proxy(ip_url: str) -> None:
    result = run(f"http://127.0.0.1:{servers.closed_port()}", f"{ip_url}/ip")

    assert result.error == "Không kết nối được tới proxy"


def test_silent_proxy_times_out(ip_url: str) -> None:
    with servers.black_hole() as port:
        result = run(f"http://127.0.0.1:{port}", f"{ip_url}/ip", timeout=0.5)

    assert result.error == "Hết thời gian chờ"


@pytest.mark.parametrize(
    ("path", "error"),
    [("/500", "Proxy trả lỗi HTTP 500"), ("/broken", "Không đọc được IP trả về")],
)
def test_bad_answers(ip_url: str, http_proxy_port: int, path: str, error: str) -> None:
    assert run(f"http://127.0.0.1:{http_proxy_port}", f"{ip_url}{path}").error == error


def test_plain_text_ip_answer_is_accepted(ip_url: str, http_proxy_port: int) -> None:
    assert (
        run(f"http://127.0.0.1:{http_proxy_port}", f"{ip_url}/text").exit_ip == servers.FAKE_EXIT_IP
    )


# ----- no proxy: the machine's own IP (browser-runtime, D19) -----


def run_direct(url: str, timeout: float = 5) -> CheckResult:
    return asyncio.run(check(None, url=url, timeout=timeout, geoip=FakeGeoIP()))


def test_direct_check_reads_the_ip_without_a_proxy(ip_url: str) -> None:
    result = run_direct(f"{ip_url}/ip")

    assert result.ok, result.error
    assert result.exit_ip is not None
    assert result.latency_ms is not None


def test_direct_check_failure_does_not_mention_a_proxy() -> None:
    result = run_direct(f"http://127.0.0.1:{servers.closed_port()}/ip")

    assert not result.ok
    assert result.error == "Không kết nối được dịch vụ kiểm tra IP"
    assert "proxy" not in result.error.lower()


def test_direct_check_http_error_does_not_mention_a_proxy(ip_url: str) -> None:
    result = run_direct(f"{ip_url}/500")

    assert not result.ok
    assert result.error == "Dịch vụ kiểm tra trả lỗi HTTP 500"
