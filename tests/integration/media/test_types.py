"""D30: types users give files, filters by type and source, an upload that carries a type."""

import os
from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.media import service
from app.modules.media.models import MediaItem, MediaType
from tests.integration.media.conftest import add_item
from tests.integration.media.test_page import add_at, tile_ids
from tests.integration.media.test_routes import upload
from tests.integration.media.test_service import PNG

OpenClient = Callable[..., TestClient]


def own_png() -> bytes:
    return PNG + os.urandom(16)


def new_type(client: TestClient, name: str) -> int:
    response = client.post("/media/types", data={"name": name})
    assert response.status_code == 201, response.text
    return int(response.json()["id"])


def test_types_are_listed_a_to_z_with_how_many_files_carry_them(
    client: TestClient, db: Session
) -> None:
    shirts = new_type(client, "  Mẫu áo ")
    logos = new_type(client, "Logo")
    for name in ("a.jpg", "b.jpg"):
        item = add_item(db, name)
        response = client.post(f"/media/{item.id}/type", data={"type_id": str(shirts)})
        assert response.status_code == 200

    assert client.get("/media/types").json() == [
        {"id": logos, "name": "Logo", "count": 0},
        {"id": shirts, "name": "Mẫu áo", "count": 2},
    ]


def test_type_names_are_unique_whatever_the_case_and_spaces(client: TestClient) -> None:
    shirts = new_type(client, "Mẫu áo")
    new_type(client, "Logo")

    duplicate = client.post("/media/types", data={"name": " logo "})
    renamed_onto = client.post(f"/media/types/{shirts}", data={"name": "LOGO"})
    own_case = client.post(f"/media/types/{shirts}", data={"name": "MẪU ÁO thun"})
    empty = client.post("/media/types", data={"name": "  "})
    long = client.post("/media/types", data={"name": "x" * 51})

    taken = {"error": "Đã có loại tên này"}
    assert duplicate.status_code == 422 and duplicate.json() == taken
    assert renamed_onto.status_code == 422 and renamed_onto.json() == taken
    assert own_case.status_code == 200 and own_case.json()["name"] == "MẪU ÁO thun"
    assert empty.status_code == 422 and empty.json() == {"error": "Tên loại không được trống"}
    assert long.status_code == 422
    assert client.post("/media/types/99999", data={"name": "x"}).status_code == 404


def test_the_database_refuses_a_duplicate_a_request_alongside_slipped_past(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    service.create_type(db, "Mẫu áo", None)
    monkeypatch.setattr(service, "_type_by_key", lambda db, key: None)  # the check saw nothing

    with pytest.raises(service.DuplicateTypeError):
        service.create_type(db, "mẫu áo", None)
    db.add(MediaType(name="x", name_key="mẫu áo"))
    with pytest.raises(IntegrityError):
        db.commit()


def test_deleting_a_type_leaves_its_files_untyped(client: TestClient, db: Session) -> None:
    shirts = new_type(client, "Mẫu áo")
    item = add_item(db, "a.jpg", type_id=shirts)

    response = client.post(f"/media/types/{shirts}/delete")

    assert response.status_code == 200
    assert response.json() == {"name": "Mẫu áo", "count": 1}
    db.expire_all()
    kept = db.get(MediaItem, item.id)
    assert kept is not None and kept.type_id is None
    assert client.get("/media/types").json() == []
    assert client.post(f"/media/types/{shirts}/delete").status_code == 404


def test_a_file_gets_a_type_and_loses_it(client: TestClient, db: Session) -> None:
    shirts = new_type(client, "Mẫu áo")
    item = add_item(db, "a.jpg", source="paste")

    typed = client.post(f"/media/{item.id}/type", data={"type_id": str(shirts)})
    untyped = client.post(f"/media/{item.id}/type", data={"type_id": ""})
    unknown = client.post(f"/media/{item.id}/type", data={"type_id": "99999"})

    assert typed.status_code == 200
    assert (typed.json()["type_id"], typed.json()["type_name"]) == (shirts, "Mẫu áo")
    assert (typed.json()["source"], typed.json()["source_label"]) == ("paste", "Dán")
    assert (untyped.json()["type_id"], untyped.json()["type_name"]) == (None, None)
    assert unknown.status_code == 422 and unknown.json() == {"error": "Không tìm thấy loại"}
    assert client.post("/media/99999/type", data={"type_id": ""}).status_code == 404


def test_filters_by_type_and_source_combine_with_kind_and_name(
    client: TestClient, db: Session
) -> None:
    shirts = new_type(client, "Mẫu áo")
    red = add_at(db, 1, "áo đỏ.jpg", type_id=shirts, source="paste")
    video = {"kind": "video", "format": "mp4", "mime": "video/mp4"}
    clip = add_at(db, 2, "áo clip.mp4", type_id=shirts, **video)
    plain = add_at(db, 3, "áo trơn.jpg")

    def ids(query: str) -> list[int]:
        return tile_ids(client.get(f"/media?{query}").text)

    def entry_ids(query: str) -> list[int]:
        return [entry["id"] for entry in client.get(f"/media/entries?{query}").json()]

    assert ids(f"type={shirts}") == entry_ids(f"type={shirts}") == [clip.id, red.id]
    assert ids("type=none") == entry_ids("type=none") == [plain.id]
    assert ids("source=paste") == entry_ids("source=paste") == [red.id]
    assert ids(f"type={shirts}&kind=video") == [clip.id]
    assert ids(f"type={shirts}&q=ao do") == [red.id]
    assert ids("type=abc&source=xyz") == [plain.id, clip.id, red.id]  # odd values are ignored


def test_an_upload_can_carry_a_type(client: TestClient, client_with: OpenClient) -> None:
    shirts = new_type(client, "Mẫu áo")
    logos = new_type(client, "Logo")
    typed = {"X-Media-Type": str(shirts)}

    fresh = upload(client, own_png(), "a.png", **typed).json()
    content = own_png()
    first = upload(client, content, "b.png").json()
    again = upload(client, content, "b.png", **typed).json()
    third = upload(client, content, "b.png", **{"X-Media-Type": str(logos)}).json()
    unknown = upload(client, own_png(), "c.png", **{"X-Media-Type": "99999"})
    no_right = upload(client_with("media.view", "media.upload"), own_png(), "d.png", **typed)

    assert (fresh["type_id"], fresh["type_name"]) == (shirts, "Mẫu áo")
    assert first["type_id"] is None
    assert again["type_id"] == shirts  # an untyped file already there gets the type
    assert third["type_id"] == shirts  # a typed one keeps its own
    assert unknown.status_code == 201 and unknown.json()["type_id"] is None
    assert no_right.status_code == 201 and no_right.json()["type_id"] is None


def test_changing_types_needs_media_manage_and_the_csrf_token(
    client: TestClient, db: Session, client_with: OpenClient
) -> None:
    shirts = new_type(client, "Mẫu áo")
    item = add_item(db, "a.jpg")
    viewer = client_with("media.view", "media.upload")
    calls = [
        ("/media/types", {"name": "Mới"}),
        (f"/media/types/{shirts}", {"name": "Mới"}),
        (f"/media/types/{shirts}/delete", {}),
        (f"/media/{item.id}/type", {"type_id": str(shirts)}),
    ]

    for path, data in calls:
        assert viewer.post(path, data=data).status_code == 403, path
    assert viewer.get("/media/types").status_code == 200
    assert client_with().get("/media/types").status_code == 403
    del client.headers["X-CSRF-Token"]
    for path, data in calls:
        assert client.post(path, data=data).status_code == 403, path
