"""D30-D31 on /media: names under tiles, type chips, Loại and Nguồn filters, the types panel."""

from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.media import service
from tests.integration.media.test_page import add_at

OpenClient = Callable[..., TestClient]
HX = {"HX-Request": "true"}


def test_tiles_show_their_name_and_their_type(client: TestClient, db: Session) -> None:
    shirts = service.create_type(db, "Mẫu áo", None)
    add_at(db, 1, "áo đỏ.jpg", type_id=shirts.id)
    add_at(db, 2, "trơn.jpg")

    html = client.get("/media").text

    assert html.count('<span class="mt-type">') == 1
    assert '<span class="mt-type">Mẫu áo</span>' in html
    assert '<figcaption class="mt-cap" title="áo đỏ.jpg · ' in html
    assert "<span>trơn.jpg</span></figcaption>" in html


def test_the_filter_row_offers_types_and_sources(client: TestClient, db: Session) -> None:
    shirts = service.create_type(db, "Mẫu áo", None)
    add_at(db, 1, "áo đỏ.jpg", type_id=shirts.id, source="paste")

    html = client.get(f"/media?type={shirts.id}&source=paste").text

    assert '<option value="none">Chưa phân loại</option>' in html
    assert f'<option value="{shirts.id}" selected>Mẫu áo</option>' in html
    assert '<option value="paste" selected>Dán</option>' in html
    assert f'data-entries-url="/media/entries?type={shirts.id}&amp;source=paste"' in html


def test_the_types_button_and_panel_need_media_manage(
    client: TestClient, client_with: OpenClient
) -> None:
    viewer = client_with("media.view")

    assert 'hx-get="/media/types/panel"' in client.get("/media").text
    assert 'hx-get="/media/types/panel"' not in viewer.get("/media").text
    assert '<select name="type"' in viewer.get("/media").text  # filtering needs media.view only
    assert viewer.get("/media/types/panel", headers=HX).status_code == 403


def test_the_panel_adds_renames_and_deletes_types(client: TestClient, db: Session) -> None:
    empty = client.get("/media/types/panel", headers=HX)
    added = client.post("/media/types", data={"name": "Mẫu áo"}, headers=HX)
    duplicate = client.post("/media/types", data={"name": " mẫu ÁO"}, headers=HX)

    assert "Chưa có loại nào." in empty.text
    assert added.status_code == 200 and added.headers["HX-Trigger"] == "mediaTypesChanged"
    assert 'aria-label="Tên loại Mẫu áo"' in added.text and "0 tệp" in added.text
    assert duplicate.status_code == 422 and "Đã có loại tên này" in duplicate.text
    assert 'value=" mẫu ÁO"' in duplicate.text and "HX-Trigger" not in duplicate.headers

    shirts = service.list_types(db)[0][0].id
    add_at(db, 1, "áo đỏ.jpg", type_id=shirts)
    client.post("/media/types", data={"name": "Logo"}, headers=HX)
    renamed = client.post(f"/media/types/{shirts}", data={"name": "Mẫu áo thun"}, headers=HX)
    clash = client.post(f"/media/types/{shirts}", data={"name": "logo"}, headers=HX)

    assert renamed.status_code == 200 and 'value="Mẫu áo thun"' in renamed.text
    assert "1 tệp" in renamed.text
    assert clash.status_code == 422 and 'value="logo"' in clash.text
    assert 'class="types-row invalid"' in clash.text and "Đã có loại tên này" in clash.text

    deleted = client.post(f"/media/types/{shirts}/delete", headers=HX)

    assert deleted.status_code == 200 and deleted.headers["HX-Trigger"] == "mediaTypesChanged"
    assert "Mẫu áo thun" not in deleted.text and 'aria-label="Tên loại Logo"' in deleted.text
    assert 'hx-confirm="Xóa loại “Logo”? 0 tệp sẽ thành Chưa phân loại, tệp không bị xóa."' in (
        deleted.text
    )
