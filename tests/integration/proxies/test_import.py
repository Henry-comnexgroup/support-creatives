import json

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.modules.proxies import service
from app.modules.proxies.models import Proxy

HX = {"HX-Request": "true", "HX-Target": "panel-body"}
SIX_LINES = "\n".join(
    [
        "1.1.1.1:8080",
        "2.2.2.2:8080:user:pass",
        "user:pass@3.3.3.3:3128",
        "socks5://u:p@4.4.4.4:1080",
        "1.1.1.1:8080",
        "khong-hop-le",
    ]
)


def count(app: FastAPI) -> int:
    with app.state.sessionmaker() as db:
        return db.scalar(select(func.count()).select_from(Proxy)) or 0


def test_import_panel(client: TestClient) -> None:
    html = client.get("/proxies/import", headers=HX).text

    assert 'name="text"' in html and 'name="default_scheme"' in html
    assert "user:pass@host:port" in html


def test_import_reports_added_duplicates_and_bad_lines(app: FastAPI, client: TestClient) -> None:
    response = client.post(
        "/proxies/import", data={"text": SIX_LINES, "default_scheme": "http"}, headers=HX
    )

    assert response.status_code == 200
    assert 'data-import-added="4"' in response.text
    assert 'data-import-duplicates="1"' in response.text
    assert "Dòng 6" in response.text and "khong-hop-le" in response.text
    assert json.loads(response.headers["HX-Trigger"])["proxiesChanged"] is True
    assert count(app) == 4
    with app.state.sessionmaker() as db:
        imported = db.scalar(select(Proxy).where(Proxy.host == "2.2.2.2"))
        assert service.reveal_password(app.state.cipher, imported) == "pass"  # type: ignore[arg-type]
        assert "pass" not in imported.password_encrypted  # type: ignore[union-attr]


def test_default_scheme_is_used_for_lines_without_one(app: FastAPI, client: TestClient) -> None:
    client.post(
        "/proxies/import", data={"text": "5.5.5.5:1080", "default_scheme": "socks5"}, headers=HX
    )

    with app.state.sessionmaker() as db:
        assert db.scalar(select(Proxy.scheme).where(Proxy.host == "5.5.5.5")) == "socks5"


def test_too_many_lines_are_refused_without_adding_anything(
    app: FastAPI, client: TestClient
) -> None:
    text = "\n".join(f"10.{i // 62500}.{i // 250 % 250}.{i % 250 + 1}:8080" for i in range(5001))

    response = client.post(
        "/proxies/import", data={"text": text, "default_scheme": "http"}, headers=HX
    )

    assert response.status_code == 422
    assert "5.000" in response.text
    assert count(app) == 0


def test_empty_paste_asks_for_lines(client: TestClient) -> None:
    response = client.post(
        "/proxies/import", data={"text": "  \n", "default_scheme": "http"}, headers=HX
    )

    assert response.status_code == 422
    assert "Dán ít nhất một dòng proxy." in response.text
