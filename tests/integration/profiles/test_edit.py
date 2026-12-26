import json
from collections.abc import Callable
from html import unescape
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.modules.identity.models import User
from app.modules.profiles import service
from app.modules.profiles.models import Profile
from tests.integration.profiles.conftest import (
    SAMPLE,
    FakeGenerator,
    add_gmail,
    add_profile,
    add_proxy,
    link,
    make_profile,
)

HX = {"HX-Request": "true", "HX-Target": "panel-body"}


@pytest.fixture(autouse=True)
def fake_generator(app: FastAPI, generator: FakeGenerator) -> None:
    """Routes make fingerprints with the generator on app.state, as the tests would otherwise
    run Camoucat for every profile."""
    app.state.fingerprint_generator = generator


def stored(app: FastAPI, name: str = "Máy 1") -> Profile | None:
    with app.state.sessionmaker() as db:
        profile = db.scalar(select(Profile).where(Profile.name == name))
        if profile is not None:
            _ = profile.gmail_links
        return profile


def events(response: Any) -> dict[str, Any]:
    return json.loads(response.headers["HX-Trigger"])


# ---------- add ----------


def test_the_page_has_an_add_button_for_managers(client: TestClient) -> None:
    html = client.get("/profiles").text

    assert 'id="add-profile"' in html and 'hx-get="/profiles/new"' in html


def test_the_add_panel_asks_for_name_proxy_accounts_and_notes_and_says_linux(
    client: TestClient,
) -> None:
    html = client.get("/profiles/new", headers=HX).text

    assert 'id="panel-title"' in html and "Thêm profile" in html
    assert 'name="name"' in html and 'name="notes"' in html
    assert 'name="os"' not in html and "Linux" in html
    assert 'name="proxy_id"' in html and 'hx-get="/profiles/_proxy-options"' in html
    assert 'hx-get="/profiles/_gmail-options"' in html


def test_create_with_a_proxy_and_two_accounts(
    app: FastAPI, client: TestClient, generator: FakeGenerator
) -> None:
    with app.state.sessionmaker() as db:
        proxy = add_proxy(db)
        first, second = add_gmail(db, "a@gmail.com"), add_gmail(db, "b@gmail.com")

    response = client.post(
        "/profiles",
        data={
            "name": "Máy 1",
            "proxy_id": str(proxy.id),
            "gmail_ids": [str(first.id), str(second.id)],
            "notes": "ghi chú",
        },
        headers=HX,
    )

    assert response.status_code == 200
    assert (
        events(response)["sc:panel-close"] is True and events(response)["profilesChanged"] is True
    )
    profile = stored(app)
    assert profile is not None and profile.os == "linux" and profile.proxy_id == proxy.id
    assert sorted(link.gmail_account_id for link in profile.gmail_links) == [first.id, second.id]
    assert generator.calls == ["linux"]
    assert "Máy 1" in client.get("/profiles").text


def test_create_without_proxy_or_accounts(app: FastAPI, client: TestClient) -> None:
    response = client.post(
        "/profiles", data={"name": "Máy 1", "os": "windows", "proxy_id": ""}, headers=HX
    )

    profile = stored(app)
    assert response.status_code == 200
    assert profile is not None and profile.proxy_id is None and profile.gmail_links == []
    assert profile.os == "linux"  # the os the client sent is ignored


def test_errors_come_back_under_their_fields_with_what_was_typed(
    app: FastAPI, client: TestClient
) -> None:
    with app.state.sessionmaker() as db:
        proxy = add_proxy(db, name="Proxy chọn rồi")
        owner = add_profile(db, "Đã có")
        taken = add_gmail(db, "da.co.chu@gmail.com")
        link(db, owner, taken)
        free = add_gmail(db, "con.trong@gmail.com")

    response = client.post(
        "/profiles",
        data={
            "name": "  đã CÓ ",
            "proxy_id": str(proxy.id),
            "gmail_ids": [str(taken.id), str(free.id)],
            "notes": "ghi chú đã gõ",
        },
        headers=HX,
    )
    html = unescape(response.text)

    assert response.status_code == 422
    assert "Tên profile này đã có." in html
    assert "da.co.chu@gmail.com đang thuộc profile “Đã có”" in html
    assert 'value="  đã CÓ "' in html
    assert "ghi chú đã gõ" in html
    assert "Proxy chọn rồi" in html  # the choice is still shown
    assert "con.trong@gmail.com" in html  # the free account stays a chip
    assert stored(app, "đã CÓ") is None


def test_a_missing_name_is_reported(client: TestClient) -> None:
    response = client.post("/profiles", data={"name": ""}, headers=HX)

    assert response.status_code == 422
    assert "Nhập tên profile." in response.text


def test_a_proxy_id_that_is_not_a_number_is_a_form_error(client: TestClient) -> None:
    response = client.post("/profiles", data={"name": "X", "proxy_id": "abc"}, headers=HX)

    assert response.status_code == 422 and "Proxy này không còn trong kho." in response.text


# ---------- edit ----------


def test_the_edit_panel_shows_the_choices_and_the_read_only_fingerprint(
    app: FastAPI, client: TestClient, admin: User, generator: FakeGenerator
) -> None:
    with app.state.sessionmaker() as db:
        proxy = add_proxy(db, name="Proxy VN", country_code="VN", status="ok")
        account = add_gmail(db, "dang.dung@gmail.com")
    profile_id = make_profile(
        app, admin, generator, "Máy 1", proxy_id=proxy.id, gmail_ids=[account.id], notes="ghi chú"
    )

    html = unescape(client.get(f"/profiles/{profile_id}/edit", headers=HX).text)

    assert "Sửa profile Máy 1" in html
    # shown, not editable: only the "Tạo lại fingerprint" block has a system choice
    assert 'id="f-os"' not in html and 'name="os"' not in html and "Linux" in html
    assert "Proxy VN" in html and "dang.dung@gmail.com" in html and "ghi chú" in html
    assert "fake linux #1" in html  # the user agent
    assert SAMPLE["navigator"]["platform"] in html
    assert SAMPLE["gpu"]["renderer"] in html
    assert "1920" in html and "1080" in html


def test_an_error_proxy_is_chosen_with_a_warning_not_a_refusal(
    app: FastAPI, client: TestClient, admin: User, generator: FakeGenerator
) -> None:
    with app.state.sessionmaker() as db:
        proxy = add_proxy(db, name="Proxy hỏng", status="error")
    profile_id = make_profile(app, admin, generator, "Máy 1", proxy_id=proxy.id)

    html = client.get(f"/profiles/{profile_id}/edit", headers=HX).text

    assert "đang lỗi" in html and "data-picker-warn" in html
    assert "data-picker-warn hidden" not in html  # shown, since the chosen proxy failed


def test_update_saves_name_notes_proxy_and_accounts(
    app: FastAPI, client: TestClient, admin: User, generator: FakeGenerator
) -> None:
    with app.state.sessionmaker() as db:
        proxy = add_proxy(db)
        account = add_gmail(db, "moi@gmail.com")
    profile_id = make_profile(app, admin, generator)

    response = client.post(
        f"/profiles/{profile_id}",
        data={
            "name": "Tên mới",
            "proxy_id": str(proxy.id),
            "gmail_ids": [str(account.id)],
            "notes": "đổi",
            "os": "linux",  # ignored: the system never changes here
        },
        headers=HX,
    )

    assert response.status_code == 200 and events(response)["profilesChanged"] is True
    profile = stored(app, "Tên mới")
    assert profile is not None and profile.os == "linux" and profile.notes == "đổi"
    assert profile.proxy_id == proxy.id and len(profile.gmail_links) == 1
    assert generator.calls == ["linux"]  # no new fingerprint


def test_saving_without_a_change_says_so(
    app: FastAPI, client: TestClient, admin: User, generator: FakeGenerator
) -> None:
    profile_id = make_profile(app, admin, generator)

    response = client.post(
        f"/profiles/{profile_id}", data={"name": "Máy 1", "proxy_id": ""}, headers=HX
    )

    toast = events(response)["sc:toast"]
    assert response.status_code == 200 and toast["tone"] == "info"
    assert "Không có gì thay đổi" in toast["message"]


def test_update_errors_keep_the_panel_and_change_nothing(
    app: FastAPI, client: TestClient, admin: User, generator: FakeGenerator
) -> None:
    make_profile(app, admin, generator, "Máy A")
    profile_id = make_profile(app, admin, generator, "Máy B")

    response = client.post(
        f"/profiles/{profile_id}", data={"name": "máy a", "proxy_id": ""}, headers=HX
    )

    assert response.status_code == 422 and "Tên profile này đã có." in response.text
    assert "Sửa profile Máy B" in response.text
    assert stored(app, "Máy B") is not None


def test_a_reminder_when_the_profile_is_open(
    app: FastAPI, client: TestClient, admin: User, generator: FakeGenerator
) -> None:
    profile_id = make_profile(app, admin, generator)
    unregister = service.register_delete_guard(lambda _id: "Đang mở trình duyệt")
    try:
        html = client.get(f"/profiles/{profile_id}/edit", headers=HX).text
    finally:
        unregister()

    assert "Đổi proxy có hiệu lực ở lần mở sau" in html


def test_unknown_profile_is_404(client: TestClient) -> None:
    assert client.get("/profiles/999/edit", headers=HX).status_code == 404
    assert client.post("/profiles/999", data={"name": "x"}, headers=HX).status_code == 404


# ---------- the pickers ----------


def options(client: TestClient, path: str, **params: Any) -> str:
    return unescape(client.get(path, params=params, headers=HX).text)


def test_proxy_options_search_name_host_exit_ip_and_country(
    app: FastAPI, client: TestClient
) -> None:
    with app.state.sessionmaker() as db:
        add_proxy(
            db, "proxy.hanoi.example.com", name="Hà Nội 1", country_code="VN", exit_ip="1.1.1.1"
        )
        add_proxy(db, "other.example.com", name="Tokyo", country_code="JP", exit_ip="2.2.2.2")

    for term, wanted, absent in [
        ("ha noi", "Hà Nội 1", "Tokyo"),
        ("hanoi.example", "Hà Nội 1", "Tokyo"),
        ("2.2.2", "Tokyo", "Hà Nội 1"),
        ("vn", "Hà Nội 1", "Tokyo"),
    ]:
        html = options(client, "/profiles/_proxy-options", q=term)
        assert wanted in html and absent not in html, term


def test_proxy_options_start_with_no_proxy_and_show_status_and_country(
    app: FastAPI, client: TestClient
) -> None:
    with app.state.sessionmaker() as db:
        add_proxy(db, "a.example.com", name="Tốt", country_code="VN", status="ok")
        add_proxy(db, "b.example.com", name="Hỏng", status="error")

    html = options(client, "/profiles/_proxy-options")

    assert html.index("Không dùng proxy") < html.index("Tốt")
    assert 'data-id=""' in html
    assert "Hoạt động" in html and "VN" in html
    assert html.count('data-warn="1"') == 1  # only the proxy that failed


def test_at_most_twenty_proxies_are_listed(app: FastAPI, client: TestClient) -> None:
    with app.state.sessionmaker() as db:
        for n in range(25):
            add_proxy(db, f"h{n}.example.com")

    html = client.get("/profiles/_proxy-options", headers=HX).text

    assert html.count('data-pick="proxy"') == 21  # 20 proxies and "no proxy"


def test_gmail_options_hide_accounts_held_by_other_profiles_and_already_chosen_ones(
    app: FastAPI, client: TestClient
) -> None:
    with app.state.sessionmaker() as db:
        other = add_profile(db, "Khác")
        link(db, other, add_gmail(db, "da.co.chu@gmail.com"))
        add_gmail(db, "con.trong@gmail.com")
        chosen = add_gmail(db, "da.chon@gmail.com")

    html = options(client, "/profiles/_gmail-options", q="gmail", gmail_ids=[chosen.id])

    assert "con.trong@gmail.com" in html
    assert "da.co.chu@gmail.com" not in html and "da.chon@gmail.com" not in html


def test_gmail_options_show_an_accounts_own_profile_its_accounts_again(
    app: FastAPI, client: TestClient
) -> None:
    with app.state.sessionmaker() as db:
        mine = add_profile(db, "Của tôi")
        link(db, mine, add_gmail(db, "cua.toi@gmail.com"))
        theirs = add_profile(db, "Của họ")
        link(db, theirs, add_gmail(db, "cua.ho@gmail.com"))

    html = options(client, "/profiles/_gmail-options", profile=mine.id)

    assert "cua.toi@gmail.com" in html and "cua.ho@gmail.com" not in html


def test_gmail_options_search_and_cap(app: FastAPI, client: TestClient) -> None:
    with app.state.sessionmaker() as db:
        for n in range(25):
            add_gmail(db, f"tai.khoan{n:02d}@gmail.com")
        add_gmail(db, "khac@example.org")

    assert "khac@example.org" in options(client, "/profiles/_gmail-options", q="example.org")
    assert "khac@example.org" not in options(client, "/profiles/_gmail-options", q="tai.khoan")
    assert client.get("/profiles/_gmail-options", headers=HX).text.count('data-pick="gmail"') == 20


def test_an_empty_search_says_so(client: TestClient) -> None:
    assert "Không tìm thấy" in client.get("/profiles/_gmail-options?q=zzz", headers=HX).text


# ---------- who may do what ----------


def test_only_profiles_manage_may_open_the_add_or_edit_forms(
    app: FastAPI, admin: User, generator: FakeGenerator, client_with: Callable[..., TestClient]
) -> None:
    profile_id = make_profile(app, admin, generator)
    reader = client_with("profiles.view")

    for response in (
        reader.get("/profiles/new", headers=HX),
        reader.post("/profiles", data={"name": "Mới", "os": "windows"}, headers=HX),
        reader.get(f"/profiles/{profile_id}/edit", headers=HX),
        reader.post(f"/profiles/{profile_id}", data={"name": "Đổi"}, headers=HX),
        reader.get("/profiles/_proxy-options", headers=HX),
        reader.get("/profiles/_gmail-options", headers=HX),
    ):
        assert response.status_code == 403

    assert stored(app, "Mới") is None and stored(app, "Máy 1") is not None


def test_the_buttons_follow_the_permissions(
    app: FastAPI, admin: User, generator: FakeGenerator, client_with: Callable[..., TestClient]
) -> None:
    profile_id = make_profile(app, admin, generator)

    reader = client_with("profiles.view").get("/profiles").text
    manager = client_with("profiles.view", "profiles.manage").get("/profiles").text

    assert 'id="add-profile"' not in reader and f"/profiles/{profile_id}/edit" not in reader
    assert 'id="add-profile"' in manager and f'hx-get="/profiles/{profile_id}/edit"' in manager


# ----- antidetect-audit T10: a proxy carries at most SC_MAX_GMAIL_PER_PROXY Gmail -----

FULL = "Proxy này đã có 2 Gmail, lưu sẽ thành 3 (tối đa 2 Gmail mỗi proxy)."


def full_proxy(app: FastAPI) -> int:
    """A proxy already carrying two Gmail accounts (the default cap)."""
    with app.state.sessionmaker() as db:
        proxy = add_proxy(db, name="Đã đủ")
        for n in range(2):
            profile = add_profile(db, f"Có {n}", proxy_id=proxy.id)
            link(db, profile, add_gmail(db, f"co{n}@gmail.com"))
        return proxy.id


def test_creating_a_profile_with_a_gmail_on_a_full_proxy_is_refused(
    app: FastAPI, client: TestClient
) -> None:
    proxy_id = full_proxy(app)
    with app.state.sessionmaker() as db:
        account = add_gmail(db, "moi@gmail.com")

    response = client.post(
        "/profiles",
        data={"name": "Mới", "proxy_id": str(proxy_id), "gmail_ids": [str(account.id)]},
        headers=HX,
    )

    assert response.status_code == 422
    assert FULL in unescape(response.text)
    assert stored(app, "Mới") is None


def test_a_profile_without_gmail_may_still_use_a_full_proxy(
    app: FastAPI, client: TestClient
) -> None:
    proxy_id = full_proxy(app)

    response = client.post(
        "/profiles", data={"name": "Trống", "proxy_id": str(proxy_id)}, headers=HX
    )

    assert response.status_code == 200
    assert stored(app, "Trống") is not None


def test_moving_a_profile_with_gmail_onto_a_full_proxy_or_adding_a_gmail_is_refused(
    app: FastAPI, client: TestClient
) -> None:
    proxy_id = full_proxy(app)
    with app.state.sessionmaker() as db:
        elsewhere = add_profile(db, "Nơi khác")
        link(db, elsewhere, add_gmail(db, "khac@gmail.com"))
        extra = add_gmail(db, "them@gmail.com")
        on_full = db.scalar(select(Profile).where(Profile.name == "Có 0"))
        assert on_full is not None
        elsewhere_id, on_full_id = elsewhere.id, on_full.id
        own = service.profile_gmail_ids(elsewhere)
        held = service.profile_gmail_ids(on_full)

    moved = client.post(
        f"/profiles/{elsewhere_id}",
        data={"name": "Nơi khác", "proxy_id": str(proxy_id), "gmail_ids": [str(i) for i in own]},
        headers=HX,
    )
    added = client.post(
        f"/profiles/{on_full_id}",
        data={
            "name": "Có 0",
            "proxy_id": str(proxy_id),
            "gmail_ids": [*(str(i) for i in held), str(extra.id)],
        },
        headers=HX,
    )

    assert moved.status_code == 422 and added.status_code == 422
    assert FULL in unescape(moved.text) and FULL in unescape(added.text)


def test_a_proxy_over_the_cap_from_before_still_lets_its_profiles_be_renamed(
    app: FastAPI, client: TestClient
) -> None:
    proxy_id = full_proxy(app)
    with app.state.sessionmaker() as db:
        crowded = add_profile(db, "Thứ ba", proxy_id=proxy_id)  # 3rd Gmail, made before the rule
        link(db, crowded, add_gmail(db, "thu.ba@gmail.com"))
        crowded_id, held = crowded.id, service.profile_gmail_ids(crowded)

    response = client.post(
        f"/profiles/{crowded_id}",
        data={
            "name": "Thứ ba (đổi tên)",
            "proxy_id": str(proxy_id),
            "gmail_ids": [str(i) for i in held],
        },
        headers=HX,
    )

    assert response.status_code == 200
    assert stored(app, "Thứ ba (đổi tên)") is not None


def test_proxy_options_show_how_many_gmail_each_proxy_carries(
    app: FastAPI, client: TestClient
) -> None:
    full_proxy(app)

    html = options(client, "/profiles/_proxy-options")

    assert "Đã đủ" in html and "2/2 Gmail" in html
