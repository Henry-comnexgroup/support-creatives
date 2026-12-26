from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.identity import clock
from app.modules.identity.models import User
from app.modules.profiles import fingerprint, service, storage
from app.modules.profiles.models import Profile
from app.modules.profiles.service import (
    LaunchSpec,
    ProfileActionError,
    ProfileForm,
    RowExtension,
)
from tests.integration.profiles.conftest import (
    FakeGenerator,
    add_gmail,
    add_profile,
    add_proxy,
)


def make(
    app: FastAPI, db: Session, actor: User, gen: FakeGenerator, name: str = "Máy 1", **kw: Any
) -> Profile:
    form = ProfileForm(name=name, **kw)
    return service.create_profile(db, app.state.settings, actor, form, gen)


def folder(app: FastAPI, profile: Profile) -> Path:
    return storage.data_dir(app.state.settings.data_dir, profile.data_key)


# ---------- clone ----------


def test_a_clone_copies_proxy_and_notes_but_nothing_that_identifies_the_machine(
    app: FastAPI, db: Session, admin: User, generator: FakeGenerator
) -> None:
    proxy, account = add_proxy(db), add_gmail(db)
    original = make(app, db, admin, generator, proxy_id=proxy.id, gmail_ids=[account.id], notes="n")
    (folder(app, original) / "cookies.sqlite").write_text("login")

    clone = service.clone_profile(db, app.state.settings, admin, original, generator)

    assert clone.name == "Máy 1 (bản sao)"
    assert (clone.os, clone.proxy_id, clone.notes) == ("linux", proxy.id, "n")
    assert clone.gmail_links == []
    assert clone.fingerprint != original.fingerprint and clone.user_agent != original.user_agent
    assert clone.data_key != original.data_key
    assert folder(app, clone).is_dir() and list(folder(app, clone).iterdir()) == []
    assert (folder(app, original) / "cookies.sqlite").read_text() == "login"


def test_clones_are_numbered(
    app: FastAPI, db: Session, admin: User, generator: FakeGenerator
) -> None:
    original = make(app, db, admin, generator)

    names = [
        service.clone_profile(db, app.state.settings, admin, original, generator).name
        for _ in range(3)
    ]

    assert names == ["Máy 1 (bản sao)", "Máy 1 (bản sao 2)", "Máy 1 (bản sao 3)"]


def test_cloning_a_clone_does_not_pile_up_suffixes(
    app: FastAPI, db: Session, admin: User, generator: FakeGenerator
) -> None:
    original = make(app, db, admin, generator)
    first = service.clone_profile(db, app.state.settings, admin, original, generator)

    second = service.clone_profile(db, app.state.settings, admin, first, generator)

    assert second.name == "Máy 1 (bản sao 2)"


def test_a_long_name_is_cut_so_the_copy_still_fits(
    app: FastAPI, db: Session, admin: User, generator: FakeGenerator
) -> None:
    original = make(app, db, admin, generator, name="x" * 100)

    clone = service.clone_profile(db, app.state.settings, admin, original, generator)

    assert len(clone.name) <= 100 and clone.name.endswith(" (bản sao)")


# ---------- regenerate ----------


def test_regenerating_replaces_the_fingerprint_and_keeps_the_folder(
    app: FastAPI,
    db: Session,
    admin: User,
    generator: FakeGenerator,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile = make(app, db, admin, generator)
    (folder(app, profile) / "cookies.sqlite").write_text("login")
    before = (profile.fingerprint, profile.user_agent, profile.data_key)
    created = profile.fingerprint_created_at
    later = datetime(2030, 1, 1, tzinfo=UTC)
    monkeypatch.setattr(clock, "now", lambda: later)

    service.regenerate_fingerprint(db, profile, generator)

    assert profile.os == "linux" and generator.calls == ["linux", "linux"]
    assert profile.fingerprint != before[0] and profile.user_agent != before[1]
    assert "linux" in profile.user_agent
    assert profile.fingerprint_created_at == later != created
    assert profile.data_key == before[2]
    assert (folder(app, profile) / "cookies.sqlite").read_text() == "login"


def test_regenerating_an_old_windows_profile_makes_it_linux(
    app: FastAPI, db: Session, admin: User, generator: FakeGenerator
) -> None:
    profile = make(app, db, admin, generator)
    profile.os = "windows"

    service.regenerate_fingerprint(db, profile, generator)

    assert profile.os == "linux" and generator.calls == ["linux", "linux"]


def test_a_clone_of_an_old_windows_profile_is_linux(
    app: FastAPI, db: Session, admin: User, generator: FakeGenerator
) -> None:
    original = make(app, db, admin, generator)
    original.os = "windows"

    clone = service.clone_profile(db, app.state.settings, admin, original, generator)

    assert clone.os == "linux"


def test_an_open_profile_cannot_be_regenerated(
    app: FastAPI, db: Session, admin: User, generator: FakeGenerator
) -> None:
    profile = make(app, db, admin, generator)
    before = profile.fingerprint
    unregister = service.register_delete_guard(lambda _id: "Đang mở trình duyệt")
    try:
        with pytest.raises(ProfileActionError, match="Đang mở trình duyệt"):
            service.regenerate_fingerprint(db, profile, generator)
    finally:
        unregister()

    assert profile.fingerprint == before and generator.calls == ["linux"]


# ---------- what the browser needs ----------


def test_launch_spec_hands_back_the_stored_fingerprint_folder_and_proxy(
    app: FastAPI, db: Session, admin: User, generator: FakeGenerator
) -> None:
    cipher = app.state.cipher
    proxy = add_proxy(
        db, "proxy.example.com", username="nguoi", password_encrypted=cipher.encrypt("mk@:/")
    )
    profile = make(app, db, admin, generator, proxy_id=proxy.id)
    stored = fingerprint.unpack(profile.fingerprint)

    spec = service.launch_spec(db, cipher, app.state.settings, profile)

    assert isinstance(spec, LaunchSpec)
    assert spec.profile_id == profile.id and spec.os == "linux"
    assert spec.fingerprint == stored
    assert spec.data_dir == folder(app, profile) and spec.data_dir.is_dir()
    assert spec.proxy_id == proxy.id
    assert spec.proxy == {
        "server": "http://proxy.example.com:8080",
        "username": "nguoi",
        "password": "mk@:/",
    }
    again = service.launch_spec(db, cipher, app.state.settings, profile)
    assert again.fingerprint == spec.fingerprint  # the same machine every time


def test_launch_spec_without_a_proxy_and_with_the_folder_gone(
    app: FastAPI, db: Session, admin: User, generator: FakeGenerator
) -> None:
    profile = make(app, db, admin, generator)
    storage.remove(app.state.settings.data_dir, profile.data_key)

    spec = service.launch_spec(db, app.state.cipher, app.state.settings, profile)

    assert spec.proxy is None and spec.proxy_id is None
    assert spec.data_dir.is_dir()  # made again


def test_launch_spec_never_returns_the_password_in_its_repr(
    app: FastAPI, db: Session, admin: User, generator: FakeGenerator
) -> None:
    cipher = app.state.cipher
    proxy = add_proxy(db, username="u", password_encrypted=cipher.encrypt("bi-mat-123"))
    profile = make(app, db, admin, generator, proxy_id=proxy.id)

    spec = service.launch_spec(db, cipher, app.state.settings, profile)

    assert "bi-mat-123" not in repr(spec)


def test_mark_opened_records_the_time_without_touching_updated_at(
    app: FastAPI, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    profile = add_profile(db)
    edited = profile.updated_at
    opened = datetime(2030, 5, 5, 12, tzinfo=UTC)
    monkeypatch.setattr(clock, "now", lambda: opened)

    service.mark_opened(db, profile.id)
    service.mark_opened(db, 9999)  # unknown id: nothing happens

    db.refresh(profile)
    assert profile.last_opened_at == opened and profile.updated_at == edited
    assert db.scalars(select(Profile)).all() == [profile]


# ---------- the places browser-runtime plugs into ----------


def test_row_extensions_come_in_the_order_registered_and_can_be_removed() -> None:
    first = RowExtension("Trình duyệt", "runtime/_cell.html", "runtime/_actions.html")
    second = RowExtension("Khác", "other/_cell.html")

    before = service.row_extensions()  # other modules may have registered theirs
    undo_first = service.register_row_extension(first)
    undo_second = service.register_row_extension(second)
    try:
        assert service.row_extensions() == [*before, first, second]
    finally:
        undo_second()
        undo_first()

    assert service.row_extensions() == before
    assert first.bulk == "" and second.actions == ""
