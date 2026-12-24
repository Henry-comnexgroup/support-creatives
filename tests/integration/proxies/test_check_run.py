import json
import time

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.modules.proxies.models import Proxy
from tests.integration.proxies.conftest import add_proxy
from tests.support import proxies as servers

HX = {"HX-Request": "true"}


def wait_until_finished(client: TestClient, limit: float = 30) -> str:
    deadline = time.monotonic() + limit
    while time.monotonic() < deadline:
        response = client.get("/proxies/check/status", headers=HX)
        if "Đã kiểm tra xong" in response.text:
            return response.headers.get("HX-Trigger", "")
        time.sleep(0.2)
    raise AssertionError("the check run did not finish")


def statuses(app: FastAPI) -> list[str]:
    with app.state.sessionmaker() as db:
        return list(db.scalars(select(Proxy.status).order_by(Proxy.id)))


def test_fifty_proxies_within_the_concurrency_limit(
    checking: FastAPI, client: TestClient, http_proxy_port: int
) -> None:
    checking.state.settings = checking.state.settings.model_copy(
        update={"proxy_check_concurrency": 5}
    )
    for i in range(50):  # distinct logins on the same local proxy, which ignores them
        add_proxy(checking, "127.0.0.1", http_proxy_port, username=f"u{i}", password="p")

    started = client.post("/proxies/check", data={"all": "1"}, headers=HX)
    events = wait_until_finished(client)

    assert started.status_code == 200 and "/50" in started.text
    run = checking.state.proxy_check_run
    assert run.done == 50 and run.ok == 50 and run.max_running <= 5
    assert statuses(checking) == ["ok"] * 50
    assert json.loads(events)["proxiesChanged"] is True


def test_second_run_is_refused_while_one_is_going(checking: FastAPI, client: TestClient) -> None:
    checking.state.settings = checking.state.settings.model_copy(
        update={"proxy_check_concurrency": 1, "proxy_check_timeout": 1}
    )
    with servers.black_hole() as port:
        ids = [
            add_proxy(checking, "127.0.0.1", port, username=f"u{i}", password="p") for i in range(2)
        ]

        first = client.post("/proxies/check", data={"ids": ids}, headers=HX)
        second = client.post("/proxies/check", data={"ids": ids}, headers=HX)
        wait_until_finished(client)

    assert first.status_code == 200
    assert second.status_code == 409
    assert (
        "Đang có lượt kiểm tra" in json.loads(second.headers["HX-Trigger"])["sc:toast"]["message"]
    )
    assert statuses(checking) == ["error", "error"]


def test_check_all_follows_the_current_filter(
    checking: FastAPI, client: TestClient, http_proxy_port: int
) -> None:
    ids = [
        add_proxy(checking, "127.0.0.1", http_proxy_port, username=f"u{i}", password="p")
        for i in range(3)
    ]
    with checking.state.sessionmaker() as db:
        for proxy_id, status in zip(ids, ["error", "error", "ok"], strict=True):
            db.get(Proxy, proxy_id).status = status  # type: ignore[union-attr]
        db.commit()

    client.post("/proxies/check", data={"all": "1", "status": "error"}, headers=HX)
    wait_until_finished(client)

    assert checking.state.proxy_check_run.total == 2


def test_nothing_to_check(checking: FastAPI, client: TestClient) -> None:
    response = client.post("/proxies/check", data={}, headers=HX)

    assert response.status_code == 422
    assert (
        json.loads(response.headers["HX-Trigger"])["sc:toast"]["message"] == "Chưa chọn proxy nào."
    )


def test_status_without_a_run_is_empty(client: TestClient) -> None:
    response = client.get("/proxies/check/status", headers=HX)

    assert response.status_code == 200 and response.text.strip() == ""


def test_page_offers_check_selected_and_check_all(client: TestClient) -> None:
    html = client.get("/proxies").text

    assert 'id="check-selected"' in html and 'id="check-all"' in html
    assert 'id="check-progress"' in html
