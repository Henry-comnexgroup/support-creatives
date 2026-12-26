"""antidetect-audit T11: the proxy page shows how many Gmail each proxy carries, and warns."""

import re
from html import unescape

from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.integration.profiles.conftest import add_gmail, add_profile, add_proxy, link


def row_of(html: str, host: str) -> str:
    match = re.search(rf'data-proxy-row="{re.escape(host)}"(.*?)</tr>', html, flags=re.S)
    assert match is not None, host
    return match.group(1)


def carry(app: FastAPI, proxy_id: int, count: int, tag: str) -> None:
    with app.state.sessionmaker() as db:
        for n in range(count):
            profile = add_profile(db, f"{tag} {n}", proxy_id=proxy_id)
            link(db, profile, add_gmail(db, f"{tag}{n}@gmail.com"))


def test_each_row_shows_its_gmail_and_a_proxy_over_the_cap_is_flagged(
    app: FastAPI, client: TestClient
) -> None:
    with app.state.sessionmaker() as db:
        crowded = add_proxy(db, "10.0.0.1", name="Đông", exit_ip="203.0.113.7").id
        ok = add_proxy(db, "10.0.0.2", name="Vừa", exit_ip="198.51.100.4").id
        add_proxy(db, "10.0.0.3", name="Trống")
    carry(app, crowded, 3, "dong")
    carry(app, ok, 1, "vua")

    html = unescape(client.get("/proxies").text)

    assert "<th" in html and "Gmail" in html
    assert re.search(r">\s*3\s*<", row_of(html, "10.0.0.1")) and "Vượt giới hạn" in row_of(
        html, "10.0.0.1"
    )
    assert re.search(r">\s*1\s*<", row_of(html, "10.0.0.2"))
    assert "Vượt giới hạn" not in row_of(html, "10.0.0.2")
    assert re.search(r">\s*0\s*<", row_of(html, "10.0.0.3"))


def test_a_proxy_in_the_24_of_another_proxy_carrying_gmail_is_flagged(
    app: FastAPI, client: TestClient
) -> None:
    with app.state.sessionmaker() as db:
        used = add_proxy(db, "10.0.0.1", name="Có Gmail", exit_ip="203.0.113.7").id
        add_proxy(db, "10.0.0.2", name="Cùng dải", exit_ip="203.0.113.200")
        add_proxy(db, "10.0.0.3", name="Dải khác", exit_ip="198.51.100.4")
    carry(app, used, 1, "co")

    html = unescape(client.get("/proxies").text)

    assert "Trùng dải với Có Gmail" in row_of(html, "10.0.0.2")
    assert "Trùng dải" not in row_of(html, "10.0.0.3")
    assert "Trùng dải" not in row_of(html, "10.0.0.1")  # its own Gmail is not a neighbour


def test_the_row_redrawn_after_a_check_keeps_the_column(
    checking: FastAPI, client: TestClient
) -> None:
    from tests.integration.proxies.conftest import add_proxy as add_stored_proxy
    from tests.support import proxies as servers

    proxy_id = add_stored_proxy(checking, "127.0.0.1", servers.closed_port())
    carry(checking, proxy_id, 3, "dong")

    response = client.post(f"/proxies/{proxy_id}/check", headers={"HX-Request": "true"})

    assert "Vượt giới hạn" in unescape(response.text)
