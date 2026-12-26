import json
from collections.abc import Callable

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.modules.identity.models import Permission, Role, User
from app.modules.proxies.models import Proxy
from tests.conftest import MakeUser
from tests.integration.proxies.conftest import CREDENTIALS, add_proxy
from tests.support import proxies as servers

HX = {"HX-Request": "true"}


def saved(app: FastAPI, proxy_id: int) -> Proxy:
    with app.state.sessionmaker() as db:
        proxy = db.get(Proxy, proxy_id)
        assert proxy is not None
        return proxy


def test_working_proxy_row_turns_green(
    checking: FastAPI, client: TestClient, http_proxy_port: int
) -> None:
    proxy_id = add_proxy(checking, "127.0.0.1", http_proxy_port)

    response = client.post(f"/proxies/{proxy_id}/check", headers=HX)

    assert response.status_code == 200
    assert response.text.lstrip().startswith(
        f'<tr data-proxy-row="127.0.0.1" id="proxy-{proxy_id}"'
    )
    assert "Hoạt động" in response.text and servers.FAKE_EXIT_IP in response.text
    assert json.loads(response.headers["HX-Trigger"])["sc:toast"]["tone"] == "success"
    proxy = saved(checking, proxy_id)
    assert (
        proxy.status == "ok"
        and proxy.exit_ip == servers.FAKE_EXIT_IP
        and proxy.latency_ms is not None
    )


def test_socks5_with_login(checking: FastAPI, client: TestClient, socks_auth_port: int) -> None:
    user, password = CREDENTIALS
    proxy_id = add_proxy(
        checking, "127.0.0.1", socks_auth_port, "socks5", username=user, password=password
    )

    client.post(f"/proxies/{proxy_id}/check", headers=HX)

    assert saved(checking, proxy_id).status == "ok"


def test_broken_proxy_row_turns_red_with_the_reason(checking: FastAPI, client: TestClient) -> None:
    proxy_id = add_proxy(checking, "127.0.0.1", servers.closed_port())

    response = client.post(f"/proxies/{proxy_id}/check", headers=HX)

    assert "Lỗi" in response.text
    assert 'title="Không kết nối được tới proxy"' in response.text
    toast = json.loads(response.headers["HX-Trigger"])["sc:toast"]
    assert toast["tone"] == "error" and "Không kết nối được tới proxy" in toast["message"]
    assert saved(checking, proxy_id).status == "error"


def test_check_needs_manage_and_an_existing_proxy(
    checking: FastAPI,
    client: TestClient,
    make_user: MakeUser,
    client_as: Callable[[User], TestClient],
) -> None:
    proxy_id = add_proxy(checking, "127.0.0.1", servers.closed_port())
    with checking.state.sessionmaker() as db:
        db.add(
            Role(key="pv", name="Chỉ xem proxy", permissions=[db.get(Permission, "proxies.view")])
        )
        db.commit()
    viewer = client_as(make_user(roles=("pv",)))

    assert viewer.post(f"/proxies/{proxy_id}/check", headers=HX).status_code == 403
    assert client.post("/proxies/99999/check", headers=HX).status_code == 404
