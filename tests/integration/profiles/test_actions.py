import json
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from jinja2 import FileSystemLoader
from sqlalchemy import select

from app.modules.identity.models import User
from app.modules.profiles import service, storage
from app.modules.profiles.models import Profile
from app.modules.profiles.service import RowExtension
from app.modules.proxies.models import Proxy
from tests.integration.profiles.conftest import (
    FakeGenerator,
    add_gmail,
    add_proxy,
    make_profile,
)

HX = {"HX-Request": "true"}


@pytest.fixture(autouse=True)
def fake_generator(app: FastAPI, generator: FakeGenerator) -> None:
    app.state.fingerprint_generator = generator


@pytest.fixture
def busy() -> Iterator[Callable[[int], None]]:
    """Make the browser look open for the given profile, as browser-runtime will."""
    blocked: set[int] = set()
    undo = service.register_delete_guard(
        lambda profile_id: "Đang mở trình duyệt" if profile_id in blocked else None
    )
    yield blocked.add
    undo()


def folder(app: FastAPI, profile_id: int) -> Path:
    with app.state.sessionmaker() as db:
        profile = service.get_profile(db, profile_id)
        assert profile is not None
        return storage.data_dir(app.state.settings.data_dir, profile.data_key)


def rows(app: FastAPI) -> list[Profile]:
    with app.state.sessionmaker() as db:
        return list(db.scalars(select(Profile).order_by(Profile.id)))


def events(response: Any) -> dict[str, Any]:
    return json.loads(response.headers["HX-Trigger"])


def toast_of(response: Any) -> dict[str, Any]:
    return events(response)["sc:toast"]


# ---------- regenerate ----------


def test_the_edit_panel_offers_regenerate_with_a_choice_of_system(
    app: FastAPI, admin: User, generator: FakeGenerator, client: TestClient
) -> None:
    profile_id = make_profile(app, admin, generator, os="windows")

    html = client.get(f"/profiles/{profile_id}/edit", headers=HX).text

    assert f'hx-post="/profiles/{profile_id}/regenerate"' in html
    assert 'id="regen-os"' in html and 'value="macos"' in html
    assert 'id="fp-box"' in html
    assert "cookie" in html.lower()  # the confirmation says what is kept and what changes
    assert "Fingerprint được sinh một lần" not in html  # D26: no line under the block's title


def test_regenerate_gives_a_new_fingerprint_and_keeps_the_folder_and_the_rest(
    app: FastAPI, admin: User, generator: FakeGenerator, client: TestClient
) -> None:
    proxy = add_proxy_row(app)
    profile_id = make_profile(app, admin, generator, os="windows", proxy_id=proxy)
    (folder(app, profile_id) / "cookies.sqlite").write_text("login")
    before = rows(app)[0]

    response = client.post(f"/profiles/{profile_id}/regenerate", data={"os": "macos"}, headers=HX)

    after = rows(app)[0]
    assert response.status_code == 200
    assert 'id="fp-box"' in response.text and "(fake macos #2)" in response.text
    assert events(response)["profilesChanged"] is True
    assert after.os == "macos" and after.user_agent != before.user_agent
    assert after.fingerprint != before.fingerprint
    assert (after.data_key, after.proxy_id, after.name) == (
        before.data_key,
        before.proxy_id,
        before.name,
    )
    assert (folder(app, profile_id) / "cookies.sqlite").read_text() == "login"


def add_proxy_row(app: FastAPI) -> int:
    with app.state.sessionmaker() as db:
        return add_proxy(db, "10.9.9.9").id


def test_regenerate_with_an_unknown_system_is_refused(
    app: FastAPI, admin: User, generator: FakeGenerator, client: TestClient
) -> None:
    profile_id = make_profile(app, admin, generator, os="windows")
    before = rows(app)[0].fingerprint

    response = client.post(f"/profiles/{profile_id}/regenerate", data={"os": "beos"}, headers=HX)

    assert response.status_code == 422
    assert "Chọn hệ điều hành" in response.text
    assert rows(app)[0].fingerprint == before and generator.calls == ["windows"]


def test_regenerate_is_refused_while_the_browser_is_open(
    app: FastAPI,
    admin: User,
    generator: FakeGenerator,
    client: TestClient,
    busy: Callable[[int], None],
) -> None:
    profile_id = make_profile(app, admin, generator)
    busy(profile_id)
    before = rows(app)[0].fingerprint

    response = client.post(f"/profiles/{profile_id}/regenerate", data={"os": "linux"}, headers=HX)

    assert response.status_code == 409
    assert toast_of(response) == {"message": "Đang mở trình duyệt", "tone": "error"}
    assert rows(app)[0].fingerprint == before


def test_regenerate_of_a_missing_profile_is_404(client: TestClient) -> None:
    assert (
        client.post("/profiles/999/regenerate", data={"os": "linux"}, headers=HX).status_code == 404
    )


# ---------- clone ----------


def test_the_row_offers_clone_and_says_what_is_copied(
    app: FastAPI, admin: User, generator: FakeGenerator, client: TestClient
) -> None:
    profile_id = make_profile(app, admin, generator)

    html = client.get("/profiles").text

    assert f'hx-post="/profiles/{profile_id}/clone"' in html
    assert 'data-confirm-tone="primary"' in html  # copying destroys nothing: not a red button
    assert 'hx-target="#panel-body"' in html
    assert "Không chép" in html or "không chép" in html


def test_clone_makes_a_copy_and_opens_its_edit_panel(
    app: FastAPI, admin: User, generator: FakeGenerator, client: TestClient
) -> None:
    proxy = add_proxy_row(app)
    with app.state.sessionmaker() as db:
        gmail_id = add_gmail(db).id
    profile_id = make_profile(
        app, admin, generator, name="Máy gốc", os="linux", proxy_id=proxy, notes="ghi chú"
    )
    with app.state.sessionmaker() as db:
        profile = service.get_profile(db, profile_id)
        assert profile is not None
        service.update_profile(
            db,
            profile,
            service.ProfileForm("Máy gốc", "linux", proxy, [gmail_id], "ghi chú"),
        )

    response = client.post(f"/profiles/{profile_id}/clone", headers=HX)

    original, copy = rows(app)
    assert response.status_code == 200
    assert copy.name == "Máy gốc (bản sao)" and copy.id != original.id
    assert (copy.os, copy.proxy_id, copy.notes) == ("linux", proxy, "ghi chú")
    assert copy.data_key != original.data_key and copy.fingerprint != original.fingerprint
    with app.state.sessionmaker() as db:
        assert service.profile_gmail_ids(service.get_profile(db, copy.id)) == []  # type: ignore[arg-type]
    assert folder(app, copy.id).is_dir() and not any(folder(app, copy.id).iterdir())
    assert f'hx-post="/profiles/{copy.id}"' in response.text  # the copy's edit panel
    assert 'value="Máy gốc (bản sao)"' in response.text
    assert events(response)["profilesChanged"] is True
    assert "bản sao" in toast_of(response)["message"]


def test_cloning_twice_numbers_the_copies(
    app: FastAPI, admin: User, generator: FakeGenerator, client: TestClient
) -> None:
    profile_id = make_profile(app, admin, generator, name="Máy gốc")

    client.post(f"/profiles/{profile_id}/clone", headers=HX)
    client.post(f"/profiles/{profile_id}/clone", headers=HX)

    assert [p.name for p in rows(app)] == ["Máy gốc", "Máy gốc (bản sao)", "Máy gốc (bản sao 2)"]


def test_clone_of_a_missing_profile_is_404(client: TestClient) -> None:
    assert client.post("/profiles/999/clone", headers=HX).status_code == 404


# ---------- delete one ----------


def test_the_row_offers_delete_and_says_the_login_is_lost(
    app: FastAPI, admin: User, generator: FakeGenerator, client: TestClient
) -> None:
    profile_id = make_profile(app, admin, generator, name="Máy cũ")

    html = client.get("/profiles").text

    assert f'hx-post="/profiles/{profile_id}/delete"' in html
    assert "đăng nhập" in html and "cookie" in html


def test_delete_removes_the_row_and_the_folder(
    app: FastAPI, admin: User, generator: FakeGenerator, client: TestClient
) -> None:
    profile_id = make_profile(app, admin, generator, name="Máy cũ")
    data = folder(app, profile_id)
    (data / "cookies.sqlite").write_text("login")

    response = client.post(f"/profiles/{profile_id}/delete", headers=HX)

    assert response.status_code == 200
    assert rows(app) == [] and not data.exists()
    assert events(response)["profilesChanged"] is True
    assert toast_of(response) == {"message": "Đã xóa profile Máy cũ.", "tone": "success"}


def test_delete_frees_the_gmail_account_and_keeps_the_proxy(
    app: FastAPI, admin: User, generator: FakeGenerator, client: TestClient
) -> None:
    proxy = add_proxy_row(app)
    with app.state.sessionmaker() as db:
        gmail_id = add_gmail(db).id
    profile_id = make_profile(app, admin, generator, proxy_id=proxy, gmail_ids=[gmail_id])

    client.post(f"/profiles/{profile_id}/delete", headers=HX)

    with app.state.sessionmaker() as db:
        assert service.taken_gmail_ids(db) == frozenset()
        assert proxy in {p.id for p in db.scalars(select(Proxy))}


def test_a_guard_stops_deleting_one_profile(
    app: FastAPI,
    admin: User,
    generator: FakeGenerator,
    client: TestClient,
    busy: Callable[[int], None],
) -> None:
    profile_id = make_profile(app, admin, generator)
    busy(profile_id)

    response = client.post(f"/profiles/{profile_id}/delete", headers=HX)

    assert response.status_code == 409
    assert toast_of(response) == {"message": "Đang mở trình duyệt", "tone": "error"}
    assert len(rows(app)) == 1 and folder(app, profile_id).is_dir()


def test_delete_says_so_when_the_folder_could_not_be_removed(
    app: FastAPI,
    admin: User,
    generator: FakeGenerator,
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile_id = make_profile(app, admin, generator)

    def refuse(root: Path, key: str) -> None:
        raise PermissionError("locked")

    monkeypatch.setattr(storage, "remove", refuse)

    response = client.post(f"/profiles/{profile_id}/delete", headers=HX)

    assert response.status_code == 200 and rows(app) == []
    assert toast_of(response)["tone"] == "error"
    assert "thư mục dữ liệu" in toast_of(response)["message"]


def test_delete_of_a_missing_profile_is_404(client: TestClient) -> None:
    assert client.post("/profiles/999/delete", headers=HX).status_code == 404


# ---------- delete many ----------


def three(app: FastAPI, admin: User, generator: FakeGenerator) -> list[int]:
    return [make_profile(app, admin, generator, name=f"Máy {n}") for n in (1, 2, 3)]


def test_the_page_has_a_bulk_bar_and_a_checkbox_per_row_for_managers(
    app: FastAPI,
    admin: User,
    generator: FakeGenerator,
    client: TestClient,
    client_with: Callable[..., TestClient],
) -> None:
    ids = three(app, admin, generator)

    html = client.get("/profiles").text
    reader = client_with("profiles.view").get("/profiles").text

    assert 'id="profile-bulk"' in html and 'data-select-all="profile-bulk"' in html
    assert 'hx-post="/profiles/bulk-delete"' in html and 'id="bulk-delete"' in html
    for profile_id in ids:
        assert f'name="ids" value="{profile_id}" form="profile-bulk"' in html
    assert "profile-bulk" not in reader and 'name="ids"' not in reader


def test_bulk_delete_removes_the_chosen_rows_and_folders(
    app: FastAPI, admin: User, generator: FakeGenerator, client: TestClient
) -> None:
    first, second, third = three(app, admin, generator)
    gone = [folder(app, first), folder(app, second)]

    response = client.post("/profiles/bulk-delete", data={"ids": [first, second]}, headers=HX)

    assert response.status_code == 200
    assert [p.id for p in rows(app)] == [third]
    assert not any(path.exists() for path in gone) and folder(app, third).is_dir()
    assert toast_of(response) == {"message": "Đã xóa 2 profile.", "tone": "success"}
    assert events(response)["profilesChanged"] is True


def test_bulk_delete_skips_what_a_guard_protects_and_says_how_many(
    app: FastAPI,
    admin: User,
    generator: FakeGenerator,
    client: TestClient,
    busy: Callable[[int], None],
) -> None:
    first, second, third = three(app, admin, generator)
    busy(second)

    response = client.post(
        "/profiles/bulk-delete", data={"ids": [first, second, third]}, headers=HX
    )

    assert [p.id for p in rows(app)] == [second] and folder(app, second).is_dir()
    message = toast_of(response)["message"]
    assert "Đã xóa 2 profile." in message and "Bỏ qua 1" in message and "đang mở" in message


def test_bulk_delete_when_everything_is_protected_is_an_error_toast(
    app: FastAPI,
    admin: User,
    generator: FakeGenerator,
    client: TestClient,
    busy: Callable[[int], None],
) -> None:
    first, second, _third = three(app, admin, generator)
    busy(first)
    busy(second)

    response = client.post("/profiles/bulk-delete", data={"ids": [first, second]}, headers=HX)

    assert toast_of(response)["tone"] == "error"
    assert "Không xóa được profile nào" in toast_of(response)["message"]
    assert len(rows(app)) == 3


def test_bulk_delete_with_nothing_chosen_is_refused(
    app: FastAPI, admin: User, generator: FakeGenerator, client: TestClient
) -> None:
    three(app, admin, generator)

    response = client.post("/profiles/bulk-delete", headers=HX)

    assert response.status_code == 422
    assert toast_of(response) == {"message": "Chưa chọn profile nào.", "tone": "error"}
    assert len(rows(app)) == 3


def test_bulk_delete_ignores_ids_that_do_not_exist_and_repeats(
    app: FastAPI, admin: User, generator: FakeGenerator, client: TestClient
) -> None:
    first, *_ = three(app, admin, generator)

    response = client.post("/profiles/bulk-delete", data={"ids": [first, first, 999]}, headers=HX)

    assert toast_of(response)["message"] == "Đã xóa 1 profile."
    assert len(rows(app)) == 2


def test_bulk_delete_mentions_a_folder_that_stayed_behind(
    app: FastAPI,
    admin: User,
    generator: FakeGenerator,
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    first, *_ = three(app, admin, generator)

    def refuse(root: Path, key: str) -> None:
        raise PermissionError("locked")

    monkeypatch.setattr(storage, "remove", refuse)

    response = client.post("/profiles/bulk-delete", data={"ids": [first]}, headers=HX)

    assert "Đã xóa 1 profile." in toast_of(response)["message"]
    assert "thư mục dữ liệu" in toast_of(response)["message"]


# ---------- extensions in the bulk bar ----------


@pytest.fixture
def extension(app: FastAPI, tmp_path: Path) -> Iterator[None]:
    folder_ = tmp_path / "templates" / "probe"
    folder_.mkdir(parents=True)
    (folder_ / "_cell.html").write_text("<i>cell</i>")
    (folder_ / "_actions.html").write_text("<i></i>")
    (folder_ / "_bulk.html").write_text(
        '<button data-ext-bulk="yes" type="button">Mở đã chọn</button>', encoding="utf-8"
    )
    app.state.templates.env.loader.loaders.append(FileSystemLoader(tmp_path / "templates"))
    undo = service.register_row_extension(
        RowExtension(
            "Trình duyệt thử", "probe/_cell.html", "probe/_actions.html", "probe/_bulk.html"
        )
    )
    yield
    undo()


def test_extension_bulk_templates_sit_inside_the_bulk_bar(
    app: FastAPI,
    admin: User,
    generator: FakeGenerator,
    client: TestClient,
    extension: None,
) -> None:
    three(app, admin, generator)

    html = client.get("/profiles").text
    bar = html[
        html.index('id="profile-bulk"') : html.index("</form>", html.index('id="profile-bulk"'))
    ]

    assert 'data-ext-bulk="yes"' in bar


def test_no_extension_means_nothing_extra_in_the_bulk_bar(
    app: FastAPI, admin: User, generator: FakeGenerator, client: TestClient
) -> None:
    three(app, admin, generator)

    assert "data-ext-bulk" not in client.get("/profiles").text


# ---------- who may do it ----------


def test_only_profiles_manage_may_regenerate_clone_or_delete(
    app: FastAPI, admin: User, generator: FakeGenerator, client_with: Callable[..., TestClient]
) -> None:
    profile_id = make_profile(app, admin, generator)
    before = rows(app)[0].fingerprint
    reader = client_with("profiles.view")

    for response in (
        reader.post(f"/profiles/{profile_id}/regenerate", data={"os": "linux"}, headers=HX),
        reader.post(f"/profiles/{profile_id}/clone", headers=HX),
        reader.post(f"/profiles/{profile_id}/delete", headers=HX),
        reader.post("/profiles/bulk-delete", data={"ids": [profile_id]}, headers=HX),
    ):
        assert response.status_code == 403

    assert len(rows(app)) == 1 and rows(app)[0].fingerprint == before
    assert folder(app, profile_id).is_dir()


def test_the_buttons_for_these_actions_follow_the_permissions(
    app: FastAPI, admin: User, generator: FakeGenerator, client_with: Callable[..., TestClient]
) -> None:
    profile_id = make_profile(app, admin, generator)

    reader = client_with("profiles.view").get("/profiles").text
    manager = client_with("profiles.view", "profiles.manage").get("/profiles").text

    for url in ("clone", "delete"):
        assert f"/profiles/{profile_id}/{url}" not in reader
        assert f'hx-post="/profiles/{profile_id}/{url}"' in manager
