from fastapi import FastAPI
from fastapi.testclient import TestClient

from tests.conftest import create_user, login_as


def test_unknown_page_renders_the_404_page_inside_the_shell(client: TestClient) -> None:
    response = client.get("/khong-co-trang-nay")

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("text/html")
    assert "Không tìm thấy trang" in response.text
    assert 'class="sb-logo"' in response.text
    assert 'href="/"' in response.text


def test_404_page_does_not_echo_the_requested_path(client: TestClient) -> None:
    response = client.get("/a%3Cscript%3Ealert(1)%3C/script%3E")

    assert response.status_code == 404
    assert "<script>alert(1)" not in response.text
    assert "alert(1)" not in response.text  # D26: no line under the title, so no path either
    assert "không tồn tại hoặc đã được chuyển đi" not in response.text


def test_json_clients_get_json_errors(client: TestClient) -> None:
    response = client.get("/khong-co", headers={"Accept": "application/json"})

    assert response.status_code == 404
    assert response.json() == {"detail": "Not Found"}


def test_missing_static_file_is_a_plain_404(client: TestClient) -> None:
    response = client.get("/static/css/khong-co.css")

    assert response.status_code == 404
    assert "sb-logo" not in response.text


def _boom_app(app: FastAPI) -> TestClient:
    @app.get("/_boom")
    def boom() -> None:
        raise RuntimeError("chi tiết nội bộ không được lộ ra")

    test_client = TestClient(app, raise_server_exceptions=False)
    login_as(app, test_client, create_user(app, roles=("admin",)))
    return test_client


def test_server_error_renders_the_500_page_without_details(app: FastAPI) -> None:
    with _boom_app(app) as client:
        response = client.get("/_boom")

    assert response.status_code == 500
    assert "Đã có lỗi xảy ra" in response.text
    assert 'class="sb-logo"' in response.text
    assert "RuntimeError" not in response.text
    assert "chi tiết nội bộ" not in response.text
    assert "đã ghi lại lỗi này" not in response.text  # D26: no line under the title


def test_server_error_for_json_clients_is_json(app: FastAPI) -> None:
    with _boom_app(app) as client:
        response = client.get("/_boom", headers={"Accept": "application/json"})

    assert response.status_code == 500
    assert response.json() == {"detail": "Lỗi máy chủ"}
