import json

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from tests.conftest import login_as


@pytest.fixture
def echo_app(app: FastAPI) -> FastAPI:
    @app.post("/_echo")
    async def echo(request: Request) -> dict[str, list[str]]:
        form = await request.form()
        return {key: [str(v) for v in form.getlist(key)] for key in form}

    @app.post("/_echo-json")
    async def echo_json(request: Request) -> dict[str, object]:
        return await request.json()

    return app


@pytest.fixture
def bare(echo_app: FastAPI, client: TestClient) -> TestClient:
    """The logged-in admin client, but without the automatic CSRF header."""
    token = client.headers.pop("X-CSRF-Token")
    client.csrf = token  # type: ignore[attr-defined]
    return client


def test_post_without_a_token_is_refused(bare: TestClient) -> None:
    assert bare.post("/_echo", data={"a": "1"}).status_code == 403


def test_wrong_header_is_refused(bare: TestClient) -> None:
    assert bare.post("/_echo", headers={"X-CSRF-Token": "sai"}).status_code == 403


def test_right_header_passes(bare: TestClient) -> None:
    response = bare.post("/_echo", data={"a": "1"}, headers={"X-CSRF-Token": bare.csrf})  # type: ignore[attr-defined]

    assert response.status_code == 200


def test_token_in_the_form_passes_and_the_route_still_reads_every_field(bare: TestClient) -> None:
    data = {"csrf_token": bare.csrf, "ten": "Trần Thị Bích", "the": ["một", "hai"]}  # type: ignore[attr-defined]

    response = bare.post("/_echo", data=data)

    assert response.status_code == 200
    assert response.json()["ten"] == ["Trần Thị Bích"]
    assert response.json()["the"] == ["một", "hai"]


def test_large_form_body_survives_the_check(bare: TestClient) -> None:
    big = "ă" * 100_000  # about 600 KB once URL-encoded, under the 1 MB limit
    response = bare.post("/_echo", data={"csrf_token": bare.csrf, "noi_dung": big})  # type: ignore[attr-defined]

    assert response.status_code == 200
    assert response.json()["noi_dung"] == [big]


def test_form_over_the_size_limit_needs_the_header(bare: TestClient) -> None:
    response = bare.post("/_echo", data={"csrf_token": bare.csrf, "x": "a" * 1_100_000})  # type: ignore[attr-defined]

    assert response.status_code == 403


def test_multipart_needs_the_header(bare: TestClient) -> None:
    files = {"tep": ("proxy.txt", b"1.2.3.4:8080", "text/plain")}

    refused = bare.post("/_echo", data={"csrf_token": bare.csrf}, files=files)  # type: ignore[attr-defined]
    passed = bare.post("/_echo", files=files, headers={"X-CSRF-Token": bare.csrf})  # type: ignore[attr-defined]

    assert refused.status_code == 403
    assert passed.status_code == 200


def test_json_needs_the_header(bare: TestClient) -> None:
    assert bare.post("/_echo-json", json={"a": 1}).status_code == 403
    passed = bare.post("/_echo-json", json={"a": 1}, headers={"X-CSRF-Token": bare.csrf})  # type: ignore[attr-defined]
    assert passed.json() == {"a": 1}


def test_htmx_refusal_comes_with_an_error_toast(bare: TestClient) -> None:
    response = bare.post("/_echo", headers={"HX-Request": "true"})

    assert response.status_code == 403
    assert json.loads(response.headers["HX-Trigger"])["sc:toast"]["tone"] == "error"


def test_html_refusal_shows_the_403_page(bare: TestClient) -> None:
    response = bare.post("/_echo", headers={"Accept": "text/html"})

    assert response.status_code == 403
    assert "tải lại trang" in response.text


def test_pages_send_the_token_to_htmx_and_forms(app: FastAPI, client: TestClient) -> None:
    html = client.get("/_ui").text
    token = client.headers["X-CSRF-Token"]

    assert f'hx-headers=\'{{"X-CSRF-Token": "{token}"}}\'' in html
    assert html.count(f'name="csrf_token" value="{token}"') >= 3  # logout + two demo forms


def test_logout_form_with_the_field_works(app: FastAPI, anon_client: TestClient, make_user) -> None:  # type: ignore[no-untyped-def]
    created = login_as(app, anon_client, make_user())
    anon_client.headers.pop("X-CSRF-Token")

    response = anon_client.post(
        "/logout", data={"csrf_token": created.session.csrf_token}, follow_redirects=False
    )

    assert response.status_code == 303
