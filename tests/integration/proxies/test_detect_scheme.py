import asyncio
import json

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.modules.proxies.checker import (
    BAD_LOGIN_SOCKS,
    NOT_DETECTED,
    detect_scheme,
)
from app.modules.proxies.models import Proxy
from tests.integration.proxies.conftest import CREDENTIALS, add_proxy
from tests.support import proxies as servers

HX = {"HX-Request": "true", "HX-Target": "panel-body"}


def detect(ip_url: str, port: int, user: str = "", password: str = ""):  # type: ignore[no-untyped-def]
    return asyncio.run(
        detect_scheme("127.0.0.1", port, user, password, url=f"{ip_url}/ip", timeout=5, geoip=None)
    )


def proxies(app: FastAPI) -> list[Proxy]:
    with app.state.sessionmaker() as db:
        return list(db.scalars(select(Proxy).order_by(Proxy.id)))


def test_finds_socks5(ip_url: str, socks_port: int) -> None:
    scheme, result = detect(ip_url, socks_port)

    assert scheme == "socks5" and result.ok and result.exit_ip == servers.FAKE_EXIT_IP


def test_finds_http(ip_url: str, http_proxy_port: int) -> None:
    scheme, result = detect(ip_url, http_proxy_port)

    assert scheme == "http" and result.ok


def test_finds_the_type_with_a_login(ip_url: str, socks_auth_port: int) -> None:
    scheme, _ = detect(ip_url, socks_auth_port, *CREDENTIALS)

    assert scheme == "socks5"


def test_a_wrong_password_is_reported_as_such_not_as_unknown_type(
    ip_url: str, socks_auth_port: int
) -> None:
    scheme, result = detect(ip_url, socks_auth_port, CREDENTIALS[0], "sai-mat-khau")

    assert scheme is None and result.error == BAD_LOGIN_SOCKS


def test_nothing_listening_is_not_detected(ip_url: str) -> None:
    scheme, result = detect(ip_url, servers.closed_port())

    assert scheme is None and result.error == NOT_DETECTED


def test_create_with_auto_stores_the_detected_type_and_the_check(
    checking: FastAPI, client: TestClient, socks_auth_port: int
) -> None:
    user, password = CREDENTIALS
    response = client.post(
        "/proxies",
        data={
            "scheme": "auto",
            "host": "127.0.0.1",
            "port": str(socks_auth_port),
            "username": user,
            "password": password,
        },
        headers=HX,
    )

    assert response.status_code == 200
    assert "socks5" in json.loads(response.headers["HX-Trigger"])["sc:toast"]["message"]
    (proxy,) = proxies(checking)
    assert proxy.scheme == "socks5" and proxy.status == "ok"
    assert proxy.exit_ip == servers.FAKE_EXIT_IP


def test_create_with_auto_refuses_when_no_type_works(checking: FastAPI, client: TestClient) -> None:
    response = client.post(
        "/proxies",
        data={"scheme": "auto", "host": "127.0.0.1", "port": str(servers.closed_port())},
        headers=HX,
    )

    assert response.status_code == 422
    assert NOT_DETECTED in response.text
    assert 'value="auto" selected' in response.text
    assert proxies(checking) == []


def test_create_with_auto_still_reports_a_bad_host_without_probing(
    checking: FastAPI, client: TestClient
) -> None:
    response = client.post(
        "/proxies", data={"scheme": "auto", "host": "!!", "port": "1080"}, headers=HX
    )

    assert response.status_code == 422
    assert "Host không hợp lệ" in response.text and 'value="auto" selected' in response.text


def test_import_detects_each_line_without_a_type(
    checking: FastAPI, client: TestClient, socks_port: int, http_proxy_port: int
) -> None:
    text = "\n".join(
        [
            f"127.0.0.1:{socks_port}",
            f"127.0.0.1:{http_proxy_port}",
            f"127.0.0.1:{servers.closed_port()}",
            f"http://127.0.0.1:{http_proxy_port}",  # names its type: duplicate
        ]
    )

    response = client.post(
        "/proxies/import", data={"text": text, "default_scheme": "auto"}, headers=HX
    )

    assert response.status_code == 200
    assert [p.scheme for p in proxies(checking)] == ["socks5", "http"]
    assert NOT_DETECTED in response.text


def test_import_with_a_real_default_type_does_not_probe(
    checking: FastAPI, client: TestClient
) -> None:
    client.post(
        "/proxies/import", data={"text": "9.9.9.9:1080", "default_scheme": "socks5"}, headers=HX
    )

    assert [(p.scheme, p.status) for p in proxies(checking)] == [("socks5", "unchecked")]


def test_check_says_which_type_works_when_the_saved_one_is_wrong(
    checking: FastAPI, client: TestClient, socks_port: int
) -> None:
    proxy_id = add_proxy(checking, "127.0.0.1", socks_port, "https")

    response = client.post(f"/proxies/{proxy_id}/check", headers={"HX-Request": "true"})

    toast = json.loads(response.headers["HX-Trigger"])["sc:toast"]
    assert toast["tone"] == "error"
    assert "thành socks5" in toast["message"]


def test_no_hint_when_no_other_type_works(checking: FastAPI, client: TestClient) -> None:
    proxy_id = add_proxy(checking, "127.0.0.1", servers.closed_port())

    response = client.post(f"/proxies/{proxy_id}/check", headers={"HX-Request": "true"})

    assert (
        "chạy được với loại"
        not in json.loads(response.headers["HX-Trigger"])["sc:toast"]["message"]
    )


def test_import_keeps_the_check_of_each_detected_line(
    checking: FastAPI, client: TestClient, socks_port: int
) -> None:
    # D35: a detected type means the proxy just worked, so it is stored as alive, not "unchecked"
    with servers.http_proxy(("user1", "pass1")) as auth_port:
        text = f"127.0.0.1:{auth_port}:user1:pass1\n127.0.0.1:{socks_port}"
        response = client.post(
            "/proxies/import", data={"text": text, "default_scheme": "auto"}, headers=HX
        )

    assert response.status_code == 200
    stored = proxies(checking)
    assert [(p.scheme, p.port, p.status) for p in stored] == [
        ("http", auth_port, "ok"),
        ("socks5", socks_port, "ok"),
    ]
    for proxy in stored:
        assert proxy.exit_ip == servers.FAKE_EXIT_IP
        assert proxy.latency_ms is not None and proxy.last_checked_at is not None
        assert proxy.last_error is None


def test_import_does_not_check_lines_that_name_their_type(
    checking: FastAPI, client: TestClient, http_proxy_port: int
) -> None:
    client.post(
        "/proxies/import",
        data={"text": f"http://127.0.0.1:{http_proxy_port}", "default_scheme": "auto"},
        headers=HX,
    )

    assert [(p.scheme, p.status, p.last_checked_at) for p in proxies(checking)] == [
        ("http", "unchecked", None)
    ]


def test_import_and_check_lists_the_proxies_of_the_paste_in_line_order(
    checking: FastAPI, http_proxy_port: int
) -> None:
    from app.modules.proxies.parsing import parse_many
    from app.modules.proxies.service import import_and_check

    known = add_proxy(checking, "9.9.9.9", 8080)
    text = "\n".join(
        [
            f"127.0.0.1:{http_proxy_port}",
            "http://9.9.9.9:8080",  # already stored: counted, not added, still listed
            f"127.0.0.1:{servers.closed_port()}",  # no type works: an error line
            "http://8.8.8.8:3128",
            f"http://127.0.0.1:{http_proxy_port}",  # the first line again, now with its type
        ]
    )
    parsed = parse_many(text, "auto")

    result = asyncio.run(import_and_check(checking.state, parsed))

    detected = next(p for p in proxies(checking) if p.port == http_proxy_port)
    fresh = next(p for p in proxies(checking) if p.host == "8.8.8.8")
    assert result.ids == [detected.id, known, fresh.id]
    assert result.new_ids == [detected.id, fresh.id]
    assert (result.added, result.duplicates) == (2, 2)
    assert (result.alive, result.dead) == (1, 0)
    assert [number for number, _label, _reason in result.errors] == [3]
