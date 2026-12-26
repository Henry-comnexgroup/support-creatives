import json
import re
from collections.abc import Callable, Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.modules.identity.models import Permission, Role, User
from app.modules.proxies import service
from app.modules.proxies.models import Proxy
from tests.conftest import MakeUser

HX = {"HX-Request": "true", "HX-Target": "panel-body"}
FORM = {
    "name": "",
    "scheme": "socks5",
    "host": "45.77.8.9",
    "port": "1080",
    "username": "u",
    "password": "bi-mat-1",
    "notes": "",
}


def stored(app: FastAPI, host: str = "45.77.8.9") -> Proxy | None:
    with app.state.sessionmaker() as db:
        return db.scalar(select(Proxy).where(Proxy.host == host))


@pytest.fixture
def viewer(
    app: FastAPI, make_user: MakeUser, client_as: Callable[[User], TestClient]
) -> TestClient:
    with app.state.sessionmaker() as db:
        db.add(
            Role(
                key="proxy_viewer",
                name="Chỉ xem proxy",
                permissions=[db.get(Permission, "proxies.view")],
            )
        )
        db.commit()
    return client_as(make_user(roles=("proxy_viewer",)))


def test_new_panel_and_create(app: FastAPI, client: TestClient) -> None:
    panel = client.get("/proxies/new", headers=HX)
    response = client.post("/proxies", data=FORM, headers=HX)

    assert 'id="panel-title"' in panel.text and 'value="socks5"' in panel.text
    assert response.status_code == 200
    events = json.loads(response.headers["HX-Trigger"])
    assert events["sc:panel-close"] is True and events["proxiesChanged"] is True
    proxy = stored(app)
    assert proxy is not None and "bi-mat-1" not in proxy.password_encrypted
    assert service.reveal_password(app.state.cipher, proxy) == "bi-mat-1"


def test_validation_errors_come_back_in_the_panel(client: TestClient) -> None:
    response = client.post("/proxies", data=FORM | {"port": "99999"}, headers=HX)

    assert response.status_code == 422
    assert "Cổng phải là số từ 1 đến 65535." in response.text
    assert 'value="45.77.8.9"' in response.text
    assert "bi-mat-1" not in response.text  # the typed password is never echoed back


def test_edit_keeps_the_password_when_left_blank(app: FastAPI, client: TestClient) -> None:
    client.post("/proxies", data=FORM, headers=HX)
    proxy = stored(app)

    panel = client.get(f"/proxies/{proxy.id}/edit", headers=HX).text  # type: ignore[union-attr]
    client.post(
        f"/proxies/{proxy.id}", data=FORM | {"name": "Nhà mạng A", "password": ""}, headers=HX
    )  # type: ignore[union-attr]

    assert "bi-mat-1" not in panel
    assert "Để trống nếu không đổi" in panel
    saved = stored(app)
    assert saved.name == "Nhà mạng A"  # type: ignore[union-attr]
    assert service.reveal_password(app.state.cipher, saved) == "bi-mat-1"  # type: ignore[arg-type]


def test_reveal_password_needs_manage(app: FastAPI, client: TestClient, viewer: TestClient) -> None:
    client.post("/proxies", data=FORM, headers=HX)
    proxy = stored(app)

    shown = client.get(f"/proxies/{proxy.id}/password", headers={"HX-Request": "true"})  # type: ignore[union-attr]

    assert shown.status_code == 200
    assert "bi-mat-1" in shown.text
    assert shown.headers["cache-control"] == "no-store"
    assert viewer.get(f"/proxies/{proxy.id}/password").status_code == 403  # type: ignore[union-attr]
    assert viewer.post("/proxies", data=FORM, headers=HX).status_code == 403


@pytest.fixture
def in_use() -> Iterator[set[int]]:
    used: set[int] = set()
    unregister = service.register_usage_counter(lambda _db, proxy_id: 1 if proxy_id in used else 0)
    yield used
    unregister()


def test_delete_one(app: FastAPI, client: TestClient, in_use: set[int]) -> None:
    client.post("/proxies", data=FORM, headers=HX)
    proxy = stored(app)
    in_use.add(proxy.id)  # type: ignore[union-attr]

    refused = client.post(f"/proxies/{proxy.id}/delete", headers={"HX-Request": "true"})  # type: ignore[union-attr]
    in_use.clear()
    deleted = client.post(f"/proxies/{proxy.id}/delete", headers={"HX-Request": "true"})  # type: ignore[union-attr]

    assert refused.status_code == 409
    assert "1 profile" in json.loads(refused.headers["HX-Trigger"])["sc:toast"]["message"]
    assert deleted.status_code == 200 and stored(app) is None


def test_missing_proxy_is_404(client: TestClient) -> None:
    assert client.get("/proxies/999/edit", headers=HX).status_code == 404
    assert re.search("404", str(client.post("/proxies/999/delete").status_code))
