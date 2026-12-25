from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.gmail_accounts import service as gmail_service
from app.modules.identity.models import User
from app.modules.profiles import fingerprint, service, storage
from app.modules.profiles.models import Profile
from app.modules.profiles.service import (
    ProfileActionError,
    ProfileFilter,
    ProfileForm,
    ProfileFormError,
)
from app.modules.proxies import service as proxy_service
from tests.integration.profiles.conftest import (
    SAMPLE,
    FakeGenerator,
    add_gmail,
    add_profile,
    add_proxy,
    link,
)


def create(app: FastAPI, db: Session, actor: User, gen: FakeGenerator, **fields: Any) -> Profile:
    form = ProfileForm(**({"name": "Máy 1"} | fields))
    return service.create_profile(db, app.state.settings, actor, form, gen)


def folder(app: FastAPI, profile: Profile) -> Path:
    return storage.data_dir(app.state.settings.data_dir, profile.data_key)


# ---------- create ----------


def test_create_stores_a_fingerprint_its_summary_and_a_folder(
    app: FastAPI, db: Session, admin: User, generator: FakeGenerator
) -> None:
    profile = create(app, db, admin, generator, notes="  máy bán hàng  ")

    assert generator.calls == ["windows"]
    assert fingerprint.unpack(profile.fingerprint)["navigator"]["userAgent"].startswith(
        "Mozilla/5.0 (fake windows #1)"
    )
    assert profile.user_agent.startswith("Mozilla/5.0 (fake windows #1)")
    assert (profile.screen_width, profile.screen_height) == (1920, 1080)
    assert profile.cpu_cores == SAMPLE["navigator"]["hardwareConcurrency"]
    assert profile.gpu_renderer == SAMPLE["gpu"]["renderer"]
    assert (profile.name, profile.name_key, profile.notes) == ("Máy 1", "máy 1", "máy bán hàng")
    assert profile.os == "windows" and profile.created_by_id == admin.id
    assert profile.fingerprint_created_at is not None and profile.last_opened_at is None
    assert len(profile.data_key) == 32
    assert folder(app, profile).is_dir()


def test_the_system_is_chosen_at_creation(
    app: FastAPI, db: Session, admin: User, generator: FakeGenerator
) -> None:
    profile = create(app, db, admin, generator, os="macos")

    assert profile.os == "macos" and generator.calls == ["macos"]


def test_a_new_profile_may_take_a_proxy_and_several_accounts(
    app: FastAPI, db: Session, admin: User, generator: FakeGenerator
) -> None:
    proxy = add_proxy(db)
    first, second = add_gmail(db, "a@gmail.com"), add_gmail(db, "b@gmail.com")

    profile = create(
        app, db, admin, generator, proxy_id=proxy.id, gmail_ids=[first.id, second.id, first.id]
    )

    assert profile.proxy_id == proxy.id
    assert sorted(link.gmail_account_id for link in profile.gmail_links) == [first.id, second.id]
    assert proxy_service.usage_count(db, proxy.id) == 1
    assert gmail_service.usage_count(db, first.id) == 1


@pytest.mark.parametrize(
    ("fields", "field", "message"),
    [
        ({"name": "   "}, "name", "Nhập tên profile."),
        ({"name": "x" * 101}, "name", "Tên profile tối đa 100 ký tự."),
        ({"notes": "x" * 501}, "notes", "Ghi chú tối đa 500 ký tự."),
        ({"os": "amiga"}, "os", "Chọn hệ điều hành."),
        ({"proxy_id": 999}, "proxy_id", "Proxy này không còn trong kho."),
        ({"gmail_ids": [999]}, "gmail_ids", "Có tài khoản Gmail không còn trong kho."),
    ],
)
def test_a_bad_form_is_refused_on_the_right_field_and_nothing_is_written(
    app: FastAPI,
    db: Session,
    admin: User,
    generator: FakeGenerator,
    fields: dict[str, Any],
    field: str,
    message: str,
) -> None:
    with pytest.raises(ProfileFormError) as caught:
        create(app, db, admin, generator, **fields)

    assert caught.value.errors == {field: message}
    assert db.scalars(select(Profile)).all() == []
    assert generator.calls == []
    assert not (app.state.settings.data_dir / "profiles").exists()


def test_all_the_errors_come_back_together(
    app: FastAPI, db: Session, admin: User, generator: FakeGenerator
) -> None:
    with pytest.raises(ProfileFormError) as caught:
        create(app, db, admin, generator, name="", os="amiga")

    assert set(caught.value.errors) == {"name", "os"}


def test_a_name_in_use_is_refused_whatever_the_case_or_spaces(
    app: FastAPI, db: Session, admin: User, generator: FakeGenerator
) -> None:
    create(app, db, admin, generator, name="Máy Bán Hàng")

    with pytest.raises(ProfileFormError) as caught:
        create(app, db, admin, generator, name="  MÁY bán HÀNG ")

    assert caught.value.errors == {"name": "Tên profile này đã có."}


def test_an_account_of_another_profile_is_refused_and_named(
    app: FastAPI, db: Session, admin: User, generator: FakeGenerator
) -> None:
    taken = add_gmail(db, "da.co.chu@gmail.com")
    create(app, db, admin, generator, name="Máy A", gmail_ids=[taken.id])

    with pytest.raises(ProfileFormError) as caught:
        create(app, db, admin, generator, name="Máy B", gmail_ids=[taken.id])

    assert "da.co.chu@gmail.com" in caught.value.errors["gmail_ids"]
    assert "Máy A" in caught.value.errors["gmail_ids"]
    assert [p.name for p in db.scalars(select(Profile))] == ["Máy A"]


# ---------- update ----------


def test_update_changes_name_notes_proxy_and_accounts_but_not_the_fingerprint(
    app: FastAPI, db: Session, admin: User, generator: FakeGenerator
) -> None:
    proxy = add_proxy(db)
    old, new = add_gmail(db, "old@gmail.com"), add_gmail(db, "new@gmail.com")
    profile = create(app, db, admin, generator, gmail_ids=[old.id])
    before = (profile.fingerprint, profile.os, profile.data_key, profile.user_agent)

    changed = service.update_profile(
        db,
        profile,
        ProfileForm(
            name="Tên mới", os="linux", proxy_id=proxy.id, gmail_ids=[new.id], notes="ghi chú"
        ),
    )

    assert changed is True
    assert (profile.name, profile.name_key, profile.notes) == ("Tên mới", "tên mới", "ghi chú")
    assert profile.proxy_id == proxy.id
    assert [link.gmail_account_id for link in profile.gmail_links] == [new.id]
    assert (profile.fingerprint, profile.os, profile.data_key, profile.user_agent) == before
    assert generator.calls == ["windows"]
    assert gmail_service.usage_count(db, old.id) == 0  # the old account is free again


def test_update_can_drop_the_proxy_and_every_account(
    app: FastAPI, db: Session, admin: User, generator: FakeGenerator
) -> None:
    proxy, account = add_proxy(db), add_gmail(db)
    profile = create(app, db, admin, generator, proxy_id=proxy.id, gmail_ids=[account.id])

    service.update_profile(db, profile, ProfileForm(name=profile.name, proxy_id=None, gmail_ids=[]))

    assert profile.proxy_id is None and profile.gmail_links == []
    assert proxy_service.usage_count(db, proxy.id) == 0


def test_saving_what_is_already_there_changes_nothing(
    app: FastAPI, db: Session, admin: User, generator: FakeGenerator
) -> None:
    account = add_gmail(db)
    profile = create(app, db, admin, generator, gmail_ids=[account.id])
    stamp = profile.updated_at

    changed = service.update_profile(
        db, profile, ProfileForm(name=" Máy 1 ", gmail_ids=[account.id], notes="")
    )

    assert changed is False and profile.updated_at == stamp


def test_a_profile_keeps_its_own_accounts_and_its_own_name_when_edited(
    app: FastAPI, db: Session, admin: User, generator: FakeGenerator
) -> None:
    account = add_gmail(db)
    profile = create(app, db, admin, generator, name="Máy A", gmail_ids=[account.id])

    service.update_profile(
        db, profile, ProfileForm(name="MÁY A", gmail_ids=[account.id], notes="đổi hoa thường")
    )

    assert profile.name == "MÁY A" and len(profile.gmail_links) == 1


def test_update_refuses_the_name_or_account_of_another_profile(
    app: FastAPI, db: Session, admin: User, generator: FakeGenerator
) -> None:
    account = add_gmail(db, "chung@gmail.com")
    create(app, db, admin, generator, name="Máy A", gmail_ids=[account.id])
    other = create(app, db, admin, generator, name="Máy B")

    with pytest.raises(ProfileFormError) as caught:
        service.update_profile(db, other, ProfileForm(name="máy a", gmail_ids=[account.id]))

    assert set(caught.value.errors) == {"name", "gmail_ids"}
    assert other.name == "Máy B" and other.gmail_links == []


# ---------- delete ----------


def test_delete_removes_the_row_the_folder_and_frees_proxy_and_account(
    app: FastAPI, db: Session, admin: User, generator: FakeGenerator
) -> None:
    proxy, account = add_proxy(db), add_gmail(db)
    profile = create(app, db, admin, generator, proxy_id=proxy.id, gmail_ids=[account.id])
    path = folder(app, profile)
    (path / "cookies.sqlite").write_text("x")

    warning = service.delete_profile(db, app.state.settings, profile)

    assert warning is None and not path.exists()
    assert db.scalars(select(Profile)).all() == []
    assert proxy_service.usage_count(db, proxy.id) == 0
    assert gmail_service.usage_count(db, account.id) == 0


def test_a_folder_that_cannot_be_removed_is_reported_but_the_row_is_gone(
    app: FastAPI,
    db: Session,
    admin: User,
    generator: FakeGenerator,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile = create(app, db, admin, generator)

    def refuse(root: Path, key: str) -> bool:
        raise PermissionError("locked")

    monkeypatch.setattr(storage, "remove", refuse)

    warning = service.delete_profile(db, app.state.settings, profile)

    assert warning is not None and "thư mục dữ liệu" in warning
    assert db.scalars(select(Profile)).all() == []


def test_a_guard_that_gives_a_reason_stops_the_delete(
    app: FastAPI, db: Session, admin: User, generator: FakeGenerator
) -> None:
    profile = create(app, db, admin, generator)
    unregister = service.register_delete_guard(lambda _id: "Đang mở trình duyệt")
    try:
        with pytest.raises(ProfileActionError, match="Đang mở trình duyệt"):
            service.delete_profile(db, app.state.settings, profile)
    finally:
        unregister()

    assert db.scalars(select(Profile)).all() == [profile] and folder(app, profile).exists()
    assert service.blocked_reason(profile.id) is None


def test_delete_many_skips_the_blocked_ones_and_counts_both(
    app: FastAPI, db: Session, admin: User, generator: FakeGenerator
) -> None:
    keep = create(app, db, admin, generator, name="Đang mở")
    gone = [create(app, db, admin, generator, name=f"Xóa {n}") for n in range(2)]
    unregister = service.register_delete_guard(lambda pid: "mở" if pid == keep.id else None)
    try:
        result = service.delete_many(db, app.state.settings, [keep.id, *(p.id for p in gone), 9999])
    finally:
        unregister()

    assert (result.deleted, result.skipped) == (2, 1)
    assert [p.name for p in db.scalars(select(Profile))] == ["Đang mở"]


# ---------- list, search, filter ----------


def listed(db: Session, **filters: str) -> list[str]:
    return [row.profile.name for row in service.list_profiles(db, ProfileFilter(**filters)).items]


def test_rows_carry_their_proxy_and_account_emails(db: Session) -> None:
    proxy = add_proxy(db, name="Proxy VN")
    profile = add_profile(db, "Máy 1", proxy_id=proxy.id)
    link(db, profile, add_gmail(db, "b@gmail.com"))
    link(db, profile, add_gmail(db, "a@gmail.com"))
    add_profile(db, "Máy 2")

    rows = {row.profile.name: row for row in service.list_profiles(db, ProfileFilter()).items}

    assert rows["Máy 1"].proxy is not None and rows["Máy 1"].proxy.name == "Proxy VN"
    assert rows["Máy 1"].emails == ["a@gmail.com", "b@gmail.com"]
    assert rows["Máy 2"].proxy is None and rows["Máy 2"].emails == []


def test_search_ignores_accents_and_case_in_name_and_notes(db: Session) -> None:
    add_profile(db, "Máy Đỗ Văn", notes="Mua hàng Shopee")
    add_profile(db, "Máy khác")

    assert listed(db, q="do van") == ["Máy Đỗ Văn"]
    assert listed(db, q="SHOPEE") == ["Máy Đỗ Văn"]
    assert listed(db, q="may") == ["Máy khác", "Máy Đỗ Văn"]


def test_search_finds_a_profile_by_its_gmail_or_its_proxy(db: Session) -> None:
    proxy = add_proxy(db, "proxy.vn.example.com", name="Hà Nội 1")
    with_proxy = add_profile(db, "Có proxy", proxy_id=proxy.id)
    with_mail = add_profile(db, "Có mail")
    add_profile(db, "Trơn")
    link(db, with_mail, add_gmail(db, "khach.hang@gmail.com"))

    assert listed(db, q="khach.hang") == ["Có mail"]
    assert listed(db, q="vn.example") == ["Có proxy"]
    assert listed(db, q="ha noi") == ["Có proxy"]
    assert with_proxy.proxy_id == proxy.id
    assert listed(db, q="không có gì khớp") == []


def test_filter_by_system(db: Session) -> None:
    add_profile(db, "Win", os="windows")
    add_profile(db, "Mac", os="macos")

    assert listed(db, os="macos") == ["Mac"]
    assert sorted(listed(db, os="")) == ["Mac", "Win"]
    assert sorted(listed(db, os="amiga")) == ["Mac", "Win"]  # an unknown value filters nothing


def test_filter_by_proxy_state(db: Session) -> None:
    good = add_proxy(db, "10.0.0.1", status="ok")
    bad = add_proxy(db, "10.0.0.2", status="error")
    add_profile(db, "Tốt", proxy_id=good.id)
    add_profile(db, "Lỗi", proxy_id=bad.id)
    add_profile(db, "Không")

    assert sorted(listed(db, proxy="has")) == ["Lỗi", "Tốt"]
    assert listed(db, proxy="none") == ["Không"]
    assert listed(db, proxy="error") == ["Lỗi"]


def test_fifty_rows_to_a_page(db: Session) -> None:
    for n in range(51):
        add_profile(db, f"Máy {n:02d}")

    first = service.list_profiles(db, ProfileFilter(), 1)
    second = service.list_profiles(db, ProfileFilter(), 2)

    assert (len(first.items), len(second.items), first.total) == (50, 1, 51)


def test_get_profile(db: Session) -> None:
    profile = add_profile(db)

    assert service.get_profile(db, profile.id) is profile
    assert service.get_profile(db, 999) is None


# ---------- two people at once, and a full disk ----------


def test_a_name_taken_between_the_check_and_the_save_is_reported_as_a_form_error(
    app: FastAPI, db: Session, admin: User
) -> None:
    def rival(os: str) -> dict[str, Any]:
        """While the fingerprint is being made, someone else saves the same name."""
        with app.state.sessionmaker() as other:
            add_profile(other, "Máy 1")
        return dict(SAMPLE)

    with pytest.raises(ProfileFormError) as caught:
        service.create_profile(db, app.state.settings, admin, ProfileForm(name="Máy 1"), rival)

    assert caught.value.errors == {"name": "Tên profile này đã có."}
    assert [p.name for p in db.scalars(select(Profile))] == ["Máy 1"]


def test_a_folder_that_cannot_be_made_does_not_undo_the_profile(
    app: FastAPI,
    db: Session,
    admin: User,
    generator: FakeGenerator,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refuse(root: Path, key: str) -> Path:
        raise PermissionError("read-only disk")

    monkeypatch.setattr(storage, "ensure", refuse)

    profile = create(app, db, admin, generator)

    assert db.scalars(select(Profile)).all() == [profile]
