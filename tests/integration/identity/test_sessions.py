from fastapi import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.modules.identity import sessions
from app.modules.identity.models import Role, User, UserSession
from tests.integration.identity.conftest import FakeClock


def make_user(db: Session, email: str = "an@example.com") -> User:
    member = db.scalars(select(Role).where(Role.key == "member")).one()
    user = User(email=email, name="An", password_hash="x", roles=[member])
    db.add(user)
    db.commit()
    return user


def new(db: Session, user: User) -> sessions.NewSession:
    return sessions.create_session(db, user, days=7, ip="10.0.0.1", user_agent="pytest")


def test_settings_default_to_seven_day_sessions(settings: Settings) -> None:
    assert settings.session_days == 7


def test_only_the_token_hash_is_stored(db: Session, fake_clock: FakeClock) -> None:
    created = new(db, make_user(db))

    row = db.scalars(select(UserSession)).one()
    assert len(created.token) >= 40
    assert row.token_hash != created.token
    assert created.token not in (row.token_hash, row.csrf_token)
    assert row.expires_at == fake_clock.current.replace(day=31)


def test_load_finds_the_session_by_token_only(db: Session, fake_clock: FakeClock) -> None:
    created = new(db, make_user(db))

    assert sessions.load_session(db, created.token).id == created.session.id  # type: ignore[union-attr]
    assert sessions.load_session(db, "token-gia") is None
    assert sessions.load_session(db, None) is None


def test_session_lasts_exactly_seven_days(db: Session, fake_clock: FakeClock) -> None:
    created = new(db, make_user(db))

    fake_clock.advance(days=7, seconds=-1)
    assert sessions.load_session(db, created.token) is not None

    fake_clock.advance(seconds=2)
    assert sessions.load_session(db, created.token) is None
    assert db.scalars(select(UserSession)).all() == []


def test_sessions_of_a_locked_user_are_dropped(db: Session, fake_clock: FakeClock) -> None:
    user = make_user(db)
    created = new(db, user)
    user.is_active = False
    db.commit()

    assert sessions.load_session(db, created.token) is None


def test_touch_writes_last_seen_at_most_once_a_minute(db: Session, fake_clock: FakeClock) -> None:
    created = new(db, make_user(db))
    first_seen = created.session.last_seen_at

    fake_clock.advance(seconds=30)
    sessions.touch(db, created.session)
    assert created.session.last_seen_at == first_seen

    fake_clock.advance(seconds=31)
    sessions.touch(db, created.session)
    assert created.session.last_seen_at == fake_clock.current


def test_revoke_others_keeps_the_current_session(db: Session, fake_clock: FakeClock) -> None:
    user = make_user(db)
    current, other = new(db, user), new(db, user)

    assert sessions.revoke_others(db, current.session) == 1
    assert sessions.load_session(db, current.token) is not None
    assert sessions.load_session(db, other.token) is None


def test_revoke_all_and_revoke_one(db: Session, fake_clock: FakeClock) -> None:
    user = make_user(db)
    first, _second = new(db, user), new(db, user)

    sessions.revoke(db, first.session)
    assert sessions.load_session(db, first.token) is None
    assert sessions.revoke_all(db, user.id) == 1


def test_cookie_flags() -> None:
    response = Response()
    sessions.set_cookie(response, "tok", days=7, secure=True)

    cookie = response.headers["set-cookie"].lower()
    for part in (
        "sc_session=tok",
        "httponly",
        "samesite=lax",
        "max-age=604800",
        "secure",
        "path=/",
    ):
        assert part in cookie, part


def test_cookie_is_not_secure_outside_prod() -> None:
    response = Response()
    sessions.set_cookie(response, "tok", days=7, secure=False)

    assert "secure" not in response.headers["set-cookie"].lower()
