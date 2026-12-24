import json
from collections.abc import Callable, Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.modules.identity.models import Permission, Role, User
from app.modules.proxies import service
from app.modules.proxies.models import Proxy
from app.modules.proxies.service import ProxyForm
from tests.conftest import MakeUser

HX = {"HX-Request": "true"}


def make(app: FastAPI, count: int) -> list[int]:
    with app.state.sessionmaker() as db:
        return [
            service.create_proxy(
                db, app.state.cipher, ProxyForm(host=f"10.0.0.{i + 1}", port="8080")
            ).id
            for i in range(count)
        ]


def hosts(app: FastAPI) -> list[str]:
    with app.state.sessionmaker() as db:
        return sorted(db.scalars(select(Proxy.host)))


def toast(response) -> dict[str, str]:  # type: ignore[no-untyped-def]
    return json.loads(response.headers["HX-Trigger"])["sc:toast"]


@pytest.fixture
def in_use() -> Iterator[set[int]]:
    used: set[int] = set()
    unregister = service.register_usage_counter(lambda _db, proxy_id: 1 if proxy_id in used else 0)
    yield used
    unregister()


def test_delete_selected(app: FastAPI, client: TestClient) -> None:
    ids = make(app, 4)

    response = client.post("/proxies/bulk-delete", data={"ids": ids[:3]}, headers=HX)

    assert response.status_code == 200
    assert toast(response)["message"] == "Đã xóa 3 proxy."
    assert json.loads(response.headers["HX-Trigger"])["proxiesChanged"] is True
    assert hosts(app) == ["10.0.0.4"]


def test_proxies_in_use_are_skipped(app: FastAPI, client: TestClient, in_use: set[int]) -> None:
    ids = make(app, 2)
    in_use.add(ids[0])

    response = client.post("/proxies/bulk-delete", data={"ids": ids}, headers=HX)

    assert toast(response)["message"] == "Đã xóa 1 proxy. Bỏ qua 1 proxy đang được profile dùng."
    assert hosts(app) == ["10.0.0.1"]


def test_nothing_selected(client: TestClient) -> None:
    response = client.post("/proxies/bulk-delete", data={}, headers=HX)

    assert response.status_code == 422
    assert toast(response)["message"] == "Chưa chọn proxy nào."


def test_bulk_bar_only_for_managers(
    app: FastAPI, client: TestClient, make_user: MakeUser, client_as: Callable[[User], TestClient]
) -> None:
    make(app, 1)
    with app.state.sessionmaker() as db:
        db.add(
            Role(key="pv", name="Chỉ xem proxy", permissions=[db.get(Permission, "proxies.view")])
        )
        db.commit()
    viewer = client_as(make_user(roles=("pv",)))

    manager_html = client.get("/proxies").text
    viewer_html = viewer.get("/proxies").text

    assert 'id="proxy-bulk"' in manager_html and 'data-select-all="proxy-bulk"' in manager_html
    assert 'form="proxy-bulk"' in manager_html
    assert 'id="proxy-bulk"' not in viewer_html and 'form="proxy-bulk"' not in viewer_html
    assert viewer.post("/proxies/bulk-delete", data={"ids": [1]}, headers=HX).status_code == 403
