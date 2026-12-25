import re
from collections.abc import Callable

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.modules.identity.models import User
from app.modules.proxies import service
from app.modules.proxies.service import ProxyForm
from tests.conftest import MakeUser


def rows(html: str) -> list[str]:
    return re.findall(r'data-proxy-row="([^"]+)"', html)


def add(app: FastAPI, host: str, **fields: object) -> None:
    with app.state.sessionmaker() as db:
        proxy = service.create_proxy(
            db,
            app.state.cipher,
            ProxyForm(
                scheme=str(fields.pop("scheme", "http")),
                host=host,
                port="8080",
                username=str(fields.pop("username", "")),
                password=str(fields.pop("password", "")),
            ),
        )
        for key, value in fields.items():
            setattr(proxy, key, value)
        db.commit()


def test_list_shows_proxies_without_passwords(app: FastAPI, client: TestClient) -> None:
    add(
        app,
        "1.1.1.1",
        scheme="socks5",
        username="u",
        password="bi-mat-proxy",
        status="ok",
        exit_ip="203.0.113.7",
        country_code="VN",
        latency_ms=120,
    )

    html = client.get("/proxies").text

    assert rows(html) == ["1.1.1.1"]
    assert "bi-mat-proxy" not in html
    assert "socks5://1.1.1.1:8080" in html
    assert "203.0.113.7" in html and "VN" in html and "120 ms" in html
    assert 'href="/proxies"' in html


def test_filters_and_search(app: FastAPI, client: TestClient) -> None:
    add(app, "1.1.1.1", status="ok", exit_ip="203.0.113.7", country_code="VN")
    add(app, "2.2.2.2", status="error", last_error="Hết thời gian chờ")
    add(
        app,
        "3.3.3.3",
        scheme="socks5",
        status="ok",
        exit_ip="198.51.100.4",
        country_code="US",
        name="Nhà cung cấp Á",
    )

    assert rows(client.get("/proxies?status=error").text) == ["2.2.2.2"]
    assert rows(client.get("/proxies?scheme=socks5").text) == ["3.3.3.3"]
    assert rows(client.get("/proxies?country=VN").text) == ["1.1.1.1"]
    assert rows(client.get("/proxies?q=203.0.113").text) == ["1.1.1.1"]
    assert rows(client.get("/proxies?q=nha cung cap a").text) == ["3.3.3.3"]
    page = client.get("/proxies").text
    assert '<option value="US">US</option>' in page and '<option value="VN">VN</option>' in page
    assert 'title="Hết thời gian chờ"' in page


def test_fifty_rows_per_page(app: FastAPI, client: TestClient) -> None:
    for i in range(60):
        add(app, f"10.0.0.{i + 1}")

    assert len(rows(client.get("/proxies").text)) == 50
    assert len(rows(client.get("/proxies?page=2").text)) == 10


def test_htmx_returns_only_the_table(app: FastAPI, client: TestClient) -> None:
    add(app, "1.1.1.1")

    html = client.get("/proxies", headers={"HX-Request": "true", "HX-Target": "proxies-table"}).text

    assert "<html" not in html and rows(html) == ["1.1.1.1"]


def test_viewers_see_proxies_but_people_without_permissions_do_not(
    make_user: MakeUser,
    client_as: Callable[[User], TestClient],
    client_with: Callable[..., TestClient],
) -> None:
    viewer = client_with("proxies.view")
    nobody = client_as(make_user(roles=()))

    assert viewer.get("/proxies").status_code == 200
    assert 'href="/proxies"' in viewer.get("/").text
    assert nobody.get("/proxies").status_code == 403
    assert 'href="/proxies"' not in nobody.get("/").text


def test_the_count_lives_in_the_table_so_it_refreshes_with_it(
    app: FastAPI, client: TestClient
) -> None:
    add(app, "1.1.1.1")
    add(app, "2.2.2.2")

    partial = client.get(
        "/proxies", headers={"HX-Request": "true", "HX-Target": "proxies-table"}
    ).text

    assert '<p class="tbl-meta" data-total="2">2 proxy</p>' in partial
