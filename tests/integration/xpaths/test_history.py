import json
import re
from collections.abc import Callable

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.modules.identity.models import User
from app.modules.xpaths import service
from app.modules.xpaths.models import XPath, XPathRevision
from app.modules.xpaths.service import XPathForm
from tests.integration.xpaths.conftest import EMAIL_INPUT, add_xpath, make_admin

HX = {"HX-Request": "true", "HX-Target": "panel-body"}
CODE = "gmail.login.email_input"


def change(app: FastAPI, actor: User, xpath_id: int, value: str) -> None:
    with app.state.sessionmaker() as db:
        xpath = service.find_xpath(db, xpath_id)
        assert xpath is not None
        service.update_xpath(db, actor, xpath, XPathForm(xpath.group, value, xpath.description))


def revision_ids(app: FastAPI, xpath_id: int) -> list[int]:
    with app.state.sessionmaker() as db:
        stmt = select(XPathRevision.id).where(XPathRevision.xpath_id == xpath_id)
        return list(db.scalars(stmt.order_by(XPathRevision.id)))


def current_value(app: FastAPI, xpath_id: int) -> str:
    with app.state.sessionmaker() as db:
        xpath = db.get(XPath, xpath_id)
        assert xpath is not None
        return xpath.value


def shown(html: str) -> list[int]:
    return [int(n) for n in re.findall(r'data-revision="(\d+)"', html)]


def history(client: TestClient, xpath_id: int) -> str:
    return client.get(f"/xpaths/{xpath_id}/history", headers=HX).text


def test_history_lists_every_value_newest_first_with_who_changed_it(
    app: FastAPI, client: TestClient, admin: User
) -> None:
    second = make_admin(app, "Người Hai")
    third = make_admin(app, "Người Ba")
    xpath_id = add_xpath(app, admin)
    change(app, second, xpath_id, "//input[@name='identifier']")
    change(app, third, xpath_id, "//input[@id='email']")

    html = history(client, xpath_id)

    ids = revision_ids(app, xpath_id)
    assert shown(html) == ids[::-1]
    assert html.index("Người Ba") < html.index("Người Hai") < html.index("Quản Trị Viên")
    assert "Mỗi lần đổi giá trị được giữ lại" not in html  # D26: no intro line under the title
    assert "//input[@id=&#39;email&#39;]" in html or "//input[@id='email']" in html
    assert 'id="panel-title"' in html and CODE in html


def test_only_the_newest_row_is_in_use_and_the_others_offer_reuse(
    app: FastAPI, client: TestClient, admin: User
) -> None:
    xpath_id = add_xpath(app, admin)
    change(app, admin, xpath_id, "//button")
    newest, oldest = revision_ids(app, xpath_id)[::-1]

    html = history(client, xpath_id)

    assert html.count("Đang dùng") == 1
    assert f"/xpaths/{xpath_id}/revert/{oldest}" in html
    assert f"/xpaths/{xpath_id}/revert/{newest}" not in html
    assert "hx-confirm" in html and "data-copy" in html


def test_reuse_makes_an_old_value_current_and_adds_a_row(
    app: FastAPI, client: TestClient, admin: User
) -> None:
    xpath_id = add_xpath(app, admin)
    change(app, admin, xpath_id, "//b")
    change(app, admin, xpath_id, "//c")
    oldest = revision_ids(app, xpath_id)[0]

    response = client.post(f"/xpaths/{xpath_id}/revert/{oldest}", headers=HX)

    assert response.status_code == 200
    assert current_value(app, xpath_id) == EMAIL_INPUT
    assert len(shown(response.text)) == 4 and "Đang dùng" in response.text
    events = json.loads(response.headers["HX-Trigger"])
    assert events["xpathsChanged"] is True and "sc:panel-close" not in events
    assert events["sc:toast"]["tone"] == "success"


def test_reusing_the_value_already_in_use_changes_nothing(
    app: FastAPI, client: TestClient, admin: User
) -> None:
    xpath_id = add_xpath(app, admin)
    change(app, admin, xpath_id, "//b")
    change(app, admin, xpath_id, EMAIL_INPUT)
    oldest = revision_ids(app, xpath_id)[0]

    response = client.post(f"/xpaths/{xpath_id}/revert/{oldest}", headers=HX)

    toast = json.loads(response.headers["HX-Trigger"])["sc:toast"]
    assert response.status_code == 200 and toast["tone"] == "info"
    assert len(revision_ids(app, xpath_id)) == 3


def test_a_revision_of_another_xpath_is_404(app: FastAPI, client: TestClient, admin: User) -> None:
    mine = add_xpath(app, admin)
    other = add_xpath(app, admin, code="gmail.login.next", value="//button")
    foreign = revision_ids(app, other)[0]

    response = client.post(f"/xpaths/{mine}/revert/{foreign}", headers=HX)

    assert response.status_code == 404 and current_value(app, mine) == EMAIL_INPUT
    assert client.post(f"/xpaths/{mine}/revert/99999", headers=HX).status_code == 404
    assert client.get("/xpaths/99999/history", headers=HX).status_code == 404


def test_an_old_value_that_no_longer_passes_is_refused_and_nothing_changes(
    app: FastAPI, client: TestClient, admin: User
) -> None:
    xpath_id = add_xpath(app, admin)
    with app.state.sessionmaker() as db:
        db.add(XPathRevision(xpath_id=xpath_id, value="//div[", changed_by_id=admin.id))
        db.commit()
    change(app, admin, xpath_id, "//b")
    broken = revision_ids(app, xpath_id)[1]

    response = client.post(f"/xpaths/{xpath_id}/revert/{broken}", headers=HX)

    toast = json.loads(response.headers["HX-Trigger"])["sc:toast"]
    assert response.status_code == 409 and toast["tone"] == "error"
    assert "Cú pháp XPath không đúng" in toast["message"]
    assert current_value(app, xpath_id) == "//b" and len(revision_ids(app, xpath_id)) == 3


def test_a_viewer_sees_the_history_but_cannot_reuse_a_value(
    app: FastAPI, admin: User, client_with: Callable[..., TestClient]
) -> None:
    xpath_id = add_xpath(app, admin)
    change(app, admin, xpath_id, "//b")
    oldest = revision_ids(app, xpath_id)[0]
    reader = client_with("xpaths.view")

    html = history(reader, xpath_id)
    response = reader.post(f"/xpaths/{xpath_id}/revert/{oldest}", headers=HX)

    assert len(shown(html)) == 2 and "Dùng lại" not in html and "data-copy" in html
    assert response.status_code == 403 and current_value(app, xpath_id) == "//b"


def test_every_row_has_a_history_button_even_for_a_viewer(
    app: FastAPI, admin: User, client_with: Callable[..., TestClient]
) -> None:
    xpath_id = add_xpath(app, admin)

    html = client_with("xpaths.view").get("/xpaths").text

    assert f'hx-get="/xpaths/{xpath_id}/history"' in html
    assert f'hx-get="/xpaths/{xpath_id}/edit"' not in html


def test_without_view_there_is_no_history(
    app: FastAPI, admin: User, client_with: Callable[..., TestClient]
) -> None:
    xpath_id = add_xpath(app, admin)

    assert client_with().get(f"/xpaths/{xpath_id}/history", headers=HX).status_code == 403
