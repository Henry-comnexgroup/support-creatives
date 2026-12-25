"""D34: a profile of its own for each Gmail account, with a live proxy."""

from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.identity.models import User
from app.modules.profiles import autosetup, storage
from app.modules.profiles.models import Profile
from app.modules.proxies import service as proxy_service
from tests.integration.profiles.conftest import (
    FakeGenerator,
    add_gmail,
    add_profile,
    add_proxy,
    link,
)


def test_alive_proxies_are_the_ones_that_passed_their_last_check(db: Session) -> None:
    ok = add_proxy(db, "10.0.0.1", status="ok")
    add_proxy(db, "10.0.0.2", status="error")
    add_proxy(db, "10.0.0.3")  # unchecked
    assert [p.id for p in proxy_service.alive_proxies(db)] == [ok.id]


def test_candidates_count_the_gmail_accounts_reaching_each_proxy(db: Session) -> None:
    # D35: "no Gmail on it yet" is what makes a proxy free, so accounts are counted, not profiles
    busy = add_proxy(db, "10.0.0.1", status="ok", latency_ms=80, country_code="US")
    idle = add_proxy(db, "10.0.0.2", status="ok")
    shared = add_profile(db, "A", proxy_id=busy.id)
    link(db, shared, add_gmail(db, "a1@gmail.com"))
    link(db, shared, add_gmail(db, "a2@gmail.com"))
    link(db, add_profile(db, "B", proxy_id=busy.id), add_gmail(db, "b@gmail.com"))
    add_profile(db, "Không Gmail", proxy_id=idle.id)
    found = {c.proxy_id: c for c in autosetup.load_candidates(db)}
    assert found[busy.id] == autosetup.Candidate(busy.id, 3, 80, "US")
    assert found[idle.id].users == 0


def test_a_proxy_whose_profile_holds_no_gmail_is_picked_first(
    app: FastAPI, db: Session, admin: User, generator: FakeGenerator
) -> None:
    with_one = add_proxy(db, "10.0.0.1", status="ok", latency_ms=10)
    without = add_proxy(db, "10.0.0.2", status="ok", latency_ms=90)
    link(db, add_profile(db, "Có Gmail", proxy_id=with_one.id), add_gmail(db, "x@gmail.com"))
    add_profile(db, "Trống", proxy_id=without.id)
    account = add_gmail(db, "a@gmail.com")

    result = autosetup.create_for_gmails(db, app.state.settings, admin, [account.id], generator)

    assert [m.proxy_id for m in result.made] == [without.id]


def test_three_accounts_on_one_profile_weigh_more_than_two_profiles_of_one(
    db: Session,
) -> None:
    crowded = add_proxy(db, "10.0.0.1", status="ok")
    spread = add_proxy(db, "10.0.0.2", status="ok")
    one = add_profile(db, "Ba Gmail", proxy_id=crowded.id)
    for n in range(3):
        link(db, one, add_gmail(db, f"c{n}@gmail.com"))
    for n in range(2):
        link(db, add_profile(db, f"P{n}", proxy_id=spread.id), add_gmail(db, f"s{n}@gmail.com"))

    assert [c.proxy_id for c in autosetup.rank(autosetup.load_candidates(db))] == [
        spread.id,
        crowded.id,
    ]


def test_the_profile_is_named_after_the_email(db: Session) -> None:
    assert autosetup.free_name(db, "a@gmail.com") == "a@gmail.com"
    add_profile(db, "A@gmail.com")
    assert autosetup.free_name(db, "a@gmail.com") == "a@gmail.com (2)"
    add_profile(db, "a@gmail.com (2)")
    assert autosetup.free_name(db, "a@gmail.com") == "a@gmail.com (3)"


def test_a_long_email_is_cut_to_fit_the_name(db: Session) -> None:
    email = "x" * 110 + "@gmail.com"
    name = autosetup.free_name(db, email)
    assert name == email[:100]
    add_profile(db, name)
    second = autosetup.free_name(db, email)
    assert len(second) == 100
    assert second.endswith(" (2)")


def test_profiles_are_made_for_the_accounts_without_one(
    app: FastAPI, db: Session, admin: User, generator: FakeGenerator
) -> None:
    first = add_proxy(db, "10.0.0.1", status="ok", latency_ms=50)
    second = add_proxy(db, "10.0.0.2", status="ok", latency_ms=90)
    add_proxy(db, "10.0.0.3", status="error")
    add_proxy(db, "10.0.0.4", status="ok", country_code="VN")
    a, b = add_gmail(db, "a@gmail.com"), add_gmail(db, "b@gmail.com")
    held = add_gmail(db, "c@gmail.com")
    link(db, add_profile(db, "Máy cũ"), held)

    result = autosetup.create_for_gmails(
        db, app.state.settings, admin, [a.id, b.id, held.id], generator
    )

    assert result.skipped == 1
    assert result.failed == []
    assert result.without_proxy == 0
    assert [(m.email, m.proxy_id) for m in result.made] == [
        ("a@gmail.com", first.id),
        ("b@gmail.com", second.id),
    ]
    for made in result.made:
        profile = db.get(Profile, made.profile_id)
        assert profile is not None
        assert profile.name == made.email
        assert profile.os == "windows"
        assert profile.notes == autosetup.AUTO_NOTE
        assert [link.gmail_account_id for link in profile.gmail_links] == [made.gmail_id]
        assert storage.data_dir(app.state.settings.data_dir, profile.data_key).is_dir()
    assert generator.calls == ["windows", "windows"]


def test_without_a_live_proxy_the_profile_has_none(
    app: FastAPI, db: Session, admin: User, generator: FakeGenerator
) -> None:
    account = add_gmail(db, "a@gmail.com")
    result = autosetup.create_for_gmails(db, app.state.settings, admin, [account.id], generator)
    assert result.without_proxy == 1
    assert result.made[0].proxy_id is None


def test_one_failure_does_not_stop_the_others(
    app: FastAPI, db: Session, admin: User, generator: FakeGenerator
) -> None:
    a, b = add_gmail(db, "a@gmail.com"), add_gmail(db, "b@gmail.com")
    calls = 0

    def flaky(os: str) -> dict:  # type: ignore[type-arg]
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("camoucat broke")
        return generator(os)

    result = autosetup.create_for_gmails(db, app.state.settings, admin, [a.id, b.id], flaky)

    assert [m.email for m in result.made] == ["b@gmail.com"]
    assert [(gmail_id, email) for gmail_id, email, _reason in result.failed] == [
        (a.id, "a@gmail.com")
    ]
    names = db.scalars(select(Profile.name)).all()
    assert names == ["b@gmail.com"]
