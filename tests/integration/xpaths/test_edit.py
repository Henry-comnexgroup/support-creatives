import json
import re
from collections.abc import Callable

from fastapi import FastAPI
from fastapi.testclient import TestClient
from markupsafe import escape
from sqlalchemy import select

from app.modules.identity.models import User
from app.modules.xpaths import service
from app.modules.xpaths.models import XPath, XPathRevision
from tests.integration.xpaths.conftest import EMAIL_INPUT, add_xpath

HX = {"HX-Request": "true", "HX-Target": "panel-body"}
CODE = "gmail.login.email_input"
NEW_CODE = "gmail.o_email_o_buoc_1"
FORM = {"group": "gmail", "value": EMAIL_INPUT, "description": "Ô email ở bước 1"}


def stored(app: FastAPI, code: str = CODE) -> XPath | None:
    with app.state.sessionmaker() as db:
        return db.scalar(select(XPath).where(XPath.code == code))


def revision_count(app: FastAPI) -> int:
    with app.state.sessionmaker() as db:
        return len(db.scalars(select(XPathRevision.id)).all())


def test_the_page_has_an_add_button_for_managers(client: TestClient) -> None:
    html = client.get("/xpaths").text

    assert 'id="add-xpath"' in html and 'hx-get="/xpaths/new"' in html


def test_new_panel_and_create(app: FastAPI, client: TestClient) -> None:
    panel = client.get("/xpaths/new", headers=HX).text
    response = client.post("/xpaths", data=FORM, headers=HX)

    assert 'id="panel-title"' in panel and "Thêm XPath" in panel
    assert 'name="group"' in panel and 'name="code"' not in panel
    assert "không đổi được sau khi tạo" in panel
    assert response.status_code == 200
    events = json.loads(response.headers["HX-Trigger"])
    assert events["sc:panel-close"] is True and events["xpathsChanged"] is True
    xpath = stored(app, NEW_CODE)
    assert (
        xpath is not None and xpath.value == EMAIL_INPUT and xpath.description == "Ô email ở bước 1"
    )
    with app.state.sessionmaker() as db:
        assert service.get_xpath(db, NEW_CODE) == EMAIL_INPUT
    assert revision_count(app) == 1


def test_errors_come_back_in_the_panel_with_what_was_typed(
    app: FastAPI, client: TestClient
) -> None:
    bad = {"group": "Sai Ma", "value": "//div[", "description": "mô tả đã gõ"}

    response = client.post("/xpaths", data=bad, headers=HX)

    assert response.status_code == 422
    assert "Nhóm gồm chữ thường" in response.text
    assert "Cú pháp XPath không đúng" in response.text
    assert 'value="Sai Ma"' in response.text and "//div[" in response.text
    assert 'value="mô tả đã gõ"' in response.text
    assert revision_count(app) == 0


def test_a_function_from_xpath_2_is_refused_in_the_panel(client: TestClient) -> None:
    response = client.post("/xpaths", data=FORM | {"value": "//a[lower-case(.)='x']"}, headers=HX)

    assert response.status_code == 422 and "Hàm lower-case()" in response.text


def test_a_missing_description_is_refused_under_its_field(app: FastAPI, client: TestClient) -> None:
    response = client.post("/xpaths", data=FORM | {"description": ""}, headers=HX)

    assert response.status_code == 422 and "Nhập mô tả" in response.text
    assert revision_count(app) == 0


def test_the_same_group_and_description_again_gets_the_next_code(
    app: FastAPI, client: TestClient
) -> None:
    client.post("/xpaths", data=FORM, headers=HX)
    client.post("/xpaths", data=FORM | {"value": "//other"}, headers=HX)

    assert stored(app, NEW_CODE).value == EMAIL_INPUT  # type: ignore[union-attr]
    assert stored(app, NEW_CODE + "_2").value == "//other"  # type: ignore[union-attr]


def test_a_code_sent_with_a_create_is_ignored(app: FastAPI, client: TestClient) -> None:
    client.post("/xpaths", data=FORM | {"code": "khac.ma"}, headers=HX)

    assert stored(app, "khac.ma") is None and stored(app, NEW_CODE) is not None


def test_the_edit_panel_shows_the_code_but_cannot_change_it(
    app: FastAPI, client: TestClient, admin: User
) -> None:
    xpath_id = add_xpath(app, admin, description="Ô email ở bước 1")

    panel = client.get(f"/xpaths/{xpath_id}/edit", headers=HX).text

    assert f"<code>{CODE}</code>" in panel and 'name="code"' not in panel
    assert str(escape(EMAIL_INPUT)) in panel and "Ô email ở bước 1" in panel
    assert "có hiệu lực ngay" in panel


def test_edit_saves_value_and_description_and_notes_the_history(
    app: FastAPI, client: TestClient, admin: User
) -> None:
    xpath_id = add_xpath(app, admin)

    response = client.post(
        f"/xpaths/{xpath_id}",
        data={"value": "//input[@name='identifier']", "description": "Mô tả mới"},
        headers=HX,
    )

    assert response.status_code == 200
    events = json.loads(response.headers["HX-Trigger"])
    assert events["sc:panel-close"] is True and events["xpathsChanged"] is True
    xpath = stored(app)
    assert (xpath.value, xpath.description) == ("//input[@name='identifier']", "Mô tả mới")  # type: ignore[union-attr]
    assert revision_count(app) == 2


def test_a_code_sent_with_an_edit_is_ignored(app: FastAPI, client: TestClient, admin: User) -> None:
    xpath_id = add_xpath(app, admin)

    client.post(
        f"/xpaths/{xpath_id}",
        data={"code": "khac.ma", "value": "//button", "description": ""},
        headers=HX,
    )

    assert stored(app, "khac.ma") is None
    assert stored(app).value == "//button"  # type: ignore[union-attr]


def test_saving_without_a_change_says_so(app: FastAPI, client: TestClient, admin: User) -> None:
    xpath_id = add_xpath(app, admin)

    response = client.post(
        f"/xpaths/{xpath_id}", data={"value": EMAIL_INPUT, "description": ""}, headers=HX
    )

    toast = json.loads(response.headers["HX-Trigger"])["sc:toast"]
    assert response.status_code == 200 and toast["tone"] == "info"
    assert "Không có gì thay đổi" in toast["message"] and revision_count(app) == 1


def test_a_bad_value_on_edit_keeps_the_panel_and_changes_nothing(
    app: FastAPI, client: TestClient, admin: User
) -> None:
    xpath_id = add_xpath(app, admin)

    response = client.post(
        f"/xpaths/{xpath_id}", data={"value": "//div[", "description": "x"}, headers=HX
    )

    assert response.status_code == 422 and "Cú pháp XPath không đúng" in response.text
    assert f"<code>{CODE}</code>" in response.text and 'name="code"' not in response.text
    assert stored(app).value == EMAIL_INPUT and revision_count(app) == 1  # type: ignore[union-attr]


def test_delete_removes_the_xpath_and_its_history(
    app: FastAPI, client: TestClient, admin: User
) -> None:
    xpath_id = add_xpath(app, admin)

    response = client.post(f"/xpaths/{xpath_id}/delete", headers={"HX-Request": "true"})

    assert response.status_code == 200 and stored(app) is None and revision_count(app) == 0
    assert json.loads(response.headers["HX-Trigger"])["xpathsChanged"] is True


def test_the_delete_confirmation_warns_that_code_will_fail(
    app: FastAPI, client: TestClient, admin: User
) -> None:
    add_xpath(app, admin)

    html = client.get("/xpaths").text

    assert re.search(r'hx-confirm="[^"]*code đang gọi mã này sẽ báo lỗi', html)


def test_only_xpaths_manage_may_change_things(
    app: FastAPI, admin: User, client_with: Callable[..., TestClient]
) -> None:
    xpath_id = add_xpath(app, admin)
    reader = client_with("xpaths.view")

    for response in (
        reader.get("/xpaths/new", headers=HX),
        reader.post("/xpaths", data=FORM, headers=HX),
        reader.get(f"/xpaths/{xpath_id}/edit", headers=HX),
        reader.post(f"/xpaths/{xpath_id}", data={"value": "//b", "description": ""}, headers=HX),
        reader.post(f"/xpaths/{xpath_id}/delete"),
    ):
        assert response.status_code == 403

    assert stored(app, NEW_CODE) is None and stored(app).value == EMAIL_INPUT  # type: ignore[union-attr]


def test_unknown_xpath_is_404(client: TestClient) -> None:
    assert client.get("/xpaths/999/edit", headers=HX).status_code == 404
    assert client.post("/xpaths/999", data={"value": "//a"}, headers=HX).status_code == 404
    assert client.post("/xpaths/999/delete").status_code == 404


def test_without_any_xpath_permission_every_route_is_403(
    app: FastAPI, admin: User, client_with: Callable[..., TestClient]
) -> None:
    xpath_id = add_xpath(app, admin)
    nobody = client_with()

    responses = [
        nobody.get("/xpaths", headers=HX),
        nobody.get("/xpaths/new", headers=HX),
        nobody.get(f"/xpaths/{xpath_id}/edit", headers=HX),
        nobody.get(f"/xpaths/{xpath_id}/history", headers=HX),
        nobody.post("/xpaths", data=FORM, headers=HX),
        nobody.post(f"/xpaths/{xpath_id}", data={"value": "//b", "description": ""}, headers=HX),
        nobody.post(f"/xpaths/{xpath_id}/delete", headers=HX),
        nobody.post(f"/xpaths/{xpath_id}/revert/1", headers=HX),
    ]

    assert [r.status_code for r in responses] == [403] * len(responses)
    assert stored(app).value == EMAIL_INPUT  # type: ignore[union-attr]


# ---------- add panel: group suggestions and code preview ----------


def preview(client: TestClient, group: str, description: str) -> str:
    response = client.get(
        "/xpaths/_code-preview", params={"group": group, "description": description}, headers=HX
    )
    assert response.status_code == 200
    return response.text


def test_the_add_panel_has_a_group_datalist_and_a_live_code_preview(
    app: FastAPI, client: TestClient, admin: User
) -> None:
    add_xpath(app, admin, code="gmail.login.email_input")
    add_xpath(app, admin, code="shopee.a.b")

    panel = client.get("/xpaths/new", headers=HX).text

    assert 'id="f-group"' in panel and 'list="xpath-groups"' in panel
    assert re.search(r'<datalist id="xpath-groups">\s*<option value="gmail">', panel)
    assert '<option value="shopee">' in panel
    assert 'id="f-description"' in panel and 'id="f-value"' in panel
    assert 'id="code-preview"' in panel and "Nhập nhóm và mô tả để xem mã" in panel
    for field in ("f-group", "f-description"):
        assert re.search(rf'id="{field}"[^>]*hx-get="/xpaths/_code-preview"', panel)
    assert panel.count('hx-trigger="input changed delay:300ms"') == 2
    assert panel.count('hx-target="#code-preview"') == 2
    assert 'name="code"' not in panel


def test_the_preview_shows_the_next_free_code(
    app: FastAPI, client: TestClient, admin: User
) -> None:
    assert "<code>gmail.o_nhap_email</code>" in preview(client, "gmail", "Ô nhập email")
    assert "Mã chính thức được chốt khi lưu" in preview(client, "gmail", "Ô nhập email")

    add_xpath(app, admin, code="gmail.o_nhap_email")

    assert "<code>gmail.o_nhap_email_2</code>" in preview(client, "gmail", "Ô nhập email")


def test_the_preview_says_what_is_wrong_with_the_group_or_waits_for_input(
    app: FastAPI, client: TestClient
) -> None:
    assert "Nhóm gồm chữ thường" in preview(client, "Sai Ma", "x")
    assert "Nhập nhóm và mô tả để xem mã" in preview(client, "", "")
    assert "Nhập nhóm và mô tả để xem mã" in preview(client, "", "Ô email")
    assert "<code>" not in preview(client, "Sai Ma", "x")
    with app.state.sessionmaker() as db:
        assert db.scalars(select(XPath.id)).all() == []


def test_the_preview_needs_xpaths_manage(client_with: Callable[..., TestClient]) -> None:
    params = {"group": "gmail", "description": "x"}

    assert client_with("xpaths.view").get("/xpaths/_code-preview", params=params).status_code == 403
    assert client_with().get("/xpaths/_code-preview", params=params).status_code == 403


def test_a_wrong_group_is_refused_under_the_group_field(client: TestClient) -> None:
    response = client.post("/xpaths", data=FORM | {"group": "1abc"}, headers=HX)

    assert response.status_code == 422
    assert re.search(r'id="f-group-err"[^>]*>Nhóm gồm chữ thường', response.text)
    assert 'id="code-preview"' in response.text
