from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.crypto import Cipher
from app.modules.proxies import service
from app.modules.proxies.checker import CheckResult
from app.modules.proxies.models import Proxy
from app.modules.proxies.service import ProxyActionError, ProxyForm, ProxyFormError


@pytest.fixture
def cipher(app: FastAPI) -> Cipher:
    return app.state.cipher


@pytest.fixture
def in_use() -> Iterator[set[int]]:
    """Pretend some proxies are used by profiles."""
    used: set[int] = set()
    unregister = service.register_usage_counter(lambda _db, proxy_id: 2 if proxy_id in used else 0)
    yield used
    unregister()


def form(**values: str) -> ProxyForm:
    return ProxyForm(**({"scheme": "socks5", "host": "45.77.8.9", "port": "1080"} | values))


def test_password_is_stored_encrypted_and_revealed_on_demand(db: Session, cipher: Cipher) -> None:
    proxy = service.create_proxy(db, cipher, form(username="u", password="mật-khẩu"))

    assert "mật-khẩu" not in proxy.password_encrypted
    assert service.reveal_password(cipher, proxy) == "mật-khẩu"
    assert "mật-khẩu" not in repr(proxy)


@pytest.mark.parametrize(
    ("values", "field", "message"),
    [
        ({"host": ""}, "host", "Host không hợp lệ."),
        ({"host": "bad host"}, "host", "Host không hợp lệ."),
        ({"port": "0"}, "port", "Cổng phải là số từ 1 đến 65535."),
        ({"port": "abc"}, "port", "Cổng phải là số từ 1 đến 65535."),
        ({"scheme": "socks4"}, "scheme", "Loại proxy không hỗ trợ."),
        ({"username": "u"}, "password", "Nhập mật khẩu cho tên đăng nhập này."),
        ({"password": "p"}, "username", "Có mật khẩu thì phải có tên đăng nhập."),
        ({"notes": "x" * 501}, "notes", "Ghi chú tối đa 500 ký tự."),
    ],
)
def test_validation_errors_per_field(
    db: Session, cipher: Cipher, values: dict[str, str], field: str, message: str
) -> None:
    with pytest.raises(ProxyFormError) as error:
        service.create_proxy(db, cipher, form(**values))

    assert error.value.errors[field] == message


def test_duplicates_are_refused(db: Session, cipher: Cipher) -> None:
    service.create_proxy(db, cipher, form(username="u", password="p"))

    with pytest.raises(ProxyFormError) as error:
        service.create_proxy(db, cipher, form(host="45.77.8.9", username="u", password="khac"))

    assert error.value.errors["host"] == "Proxy này đã có trong danh sách."


def test_update_keeps_the_password_when_left_blank(db: Session, cipher: Cipher) -> None:
    proxy = service.create_proxy(db, cipher, form(username="u", password="p1"))

    service.update_proxy(db, cipher, proxy, form(name="Đổi tên", username="u", password=""))
    assert service.reveal_password(cipher, proxy) == "p1"
    assert proxy.name == "Đổi tên"

    service.update_proxy(db, cipher, proxy, form(username="", password=""))
    assert proxy.username == "" and proxy.password_encrypted == ""


def test_playwright_proxy_and_proxy_url(db: Session, cipher: Cipher) -> None:
    socks = service.create_proxy(db, cipher, form(username="a@b", password="p:q/1"))
    plain = service.create_proxy(db, cipher, form(scheme="http", host="1.2.3.4", port="8080"))

    assert service.playwright_proxy(socks, cipher) == {
        "server": "socks5://45.77.8.9:1080",
        "username": "a@b",
        "password": "p:q/1",
    }
    assert service.playwright_proxy(plain, cipher) == {"server": "http://1.2.3.4:8080"}
    assert service.proxy_url(socks, cipher) == "socks5://a%40b:p%3Aq%2F1@45.77.8.9:1080"
    assert service.proxy_url(plain, cipher) == "http://1.2.3.4:8080"


def test_proxies_in_use_cannot_be_deleted(db: Session, cipher: Cipher, in_use: set[int]) -> None:
    used = service.create_proxy(db, cipher, form(host="1.1.1.1"))
    free = service.create_proxy(db, cipher, form(host="2.2.2.2"))
    in_use.add(used.id)

    with pytest.raises(ProxyActionError, match="2 profile"):
        service.delete_proxy(db, used)
    assert service.delete_many(db, [used.id, free.id]) == (1, 1)
    assert [p.host for p in db.scalars(select(Proxy))] == ["1.1.1.1"]


def test_import_counts_added_duplicates_and_errors(db: Session, cipher: Cipher) -> None:
    service.create_proxy(db, cipher, form(scheme="http", host="9.9.9.9", port="80"))
    text = "\n".join(
        [
            "1.1.1.1:8080",
            "2.2.2.2:8080:user:pass",
            "user:pass@3.3.3.3:3128",
            "socks5://u:p@4.4.4.4:1080",
            "9.9.9.9:80",
            "khong-hop-le",
        ]
    )

    result = service.import_proxies(db, cipher, text, "http")

    assert (result.added, result.duplicates) == (4, 1)
    assert [(n, reason[:10]) for n, _line, reason in result.errors] == [(6, "Sai định d")]
    imported = db.scalars(select(Proxy).where(Proxy.host == "2.2.2.2")).one()
    assert service.reveal_password(cipher, imported) == "pass"


def test_check_results_are_stored(db: Session, cipher: Cipher) -> None:
    proxy = service.create_proxy(db, cipher, form())

    service.apply_check_result(
        db, proxy, CheckResult(ok=True, exit_ip="203.0.113.7", country_code="VN", latency_ms=120)
    )
    assert (proxy.status, proxy.exit_ip, proxy.country_code, proxy.latency_ms) == (
        "ok",
        "203.0.113.7",
        "VN",
        120,
    )
    assert proxy.last_checked_at is not None and proxy.last_error is None

    service.apply_check_result(db, proxy, CheckResult(ok=False, error="Hết thời gian chờ"))
    assert (proxy.status, proxy.last_error, proxy.exit_ip) == (
        "error",
        "Hết thời gian chờ",
        "203.0.113.7",
    )
