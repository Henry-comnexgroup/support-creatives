"""/mcp/upload/{ticket} and /mcp/download/{ticket}: the ticket is the only credential."""

from datetime import timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.modules.identity.models import Permission, Role, User
from app.modules.mcp import tickets
from app.modules.media import service as media_service
from app.modules.media.models import MediaItem
from tests.conftest import MakeUser
from tests.integration.identity.conftest import FakeClock

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "media"
PHOTO = (FIXTURES / "photo.jpg").read_bytes()


def _role(app: FastAPI, *keys: str) -> str:
    name = "links_" + "_".join(k.replace(".", "_") for k in keys)
    with app.state.sessionmaker() as db:
        if db.query(Role).filter_by(key=name).first() is None:
            db.add(Role(key=name, name=name, permissions=[db.get(Permission, k) for k in keys]))
            db.commit()
    return name


def _upload_url(app: FastAPI, user: User) -> str:
    raw = tickets.issue_upload(app.state.settings.secret_key, user_id=user.id, now=_now())
    return f"/mcp/upload/{raw}"


def _download_url(app: FastAPI, user: User, media_id: int) -> str:
    raw = tickets.issue_download(
        app.state.settings.secret_key, user_id=user.id, media_id=media_id, now=_now()
    )
    return f"/mcp/download/{raw}"


def _now():  # type: ignore[no-untyped-def]
    from app.modules.identity import clock

    return clock.now()


@pytest.fixture
def uploader(app: FastAPI, make_user: MakeUser) -> User:
    return make_user(roles=(_role(app, "media.view", "media.upload", "mcp.use"),))


def _post(app: FastAPI, url: str, name: str = "a.jpg", data: bytes = PHOTO):  # type: ignore[no-untyped-def]
    return TestClient(app).post(url, files={"file": (name, data, "image/jpeg")})


def test_a_ticket_takes_ten_files_then_refuses(app: FastAPI, uploader: User) -> None:
    url = _upload_url(app, uploader)
    statuses = [_post(app, url).status_code for _ in range(10)]
    refused = _post(app, url)
    assert statuses == [200] * 10
    assert refused.status_code == 403
    assert refused.json() == {"detail": "Link này đã nhận đủ 10 tệp. Hãy xin link mới."}


def test_an_expired_or_changed_ticket_is_refused(
    app: FastAPI, uploader: User, fake_clock: FakeClock
) -> None:
    url = _upload_url(app, uploader)
    fake_clock.advance(minutes=10)
    expired = _post(app, url)
    changed = _post(app, _upload_url(app, uploader)[:-2] + "xx")
    assert expired.status_code == 403
    assert expired.json() == {"detail": tickets.REFUSED}
    assert changed.status_code == 403


def test_a_download_ticket_is_not_an_upload_ticket(app: FastAPI, uploader: User) -> None:
    item = _post(app, _upload_url(app, uploader)).json()
    download = _download_url(app, uploader, item["media_id"])
    response = _post(app, download.replace("download", "upload"))
    assert response.status_code == 403


def test_uploads_stop_when_the_user_loses_the_permission_or_is_locked(
    app: FastAPI, make_user: MakeUser
) -> None:
    viewer = make_user(roles=(_role(app, "media.view", "mcp.use"),))
    locked = make_user(roles=(_role(app, "media.view", "media.upload"),), is_active=False)
    for user in (viewer, locked):
        response = _post(app, _upload_url(app, user))
        assert response.status_code == 403
        assert response.json() == {"detail": "Bạn không còn quyền tải tệp lên kho."}


def test_a_file_that_is_not_an_image_or_video_is_refused(app: FastAPI, uploader: User) -> None:
    response = _post(app, _upload_url(app, uploader), "note.txt", b"just text, not media")
    assert response.status_code == 415


def test_a_type_is_given_only_by_someone_who_may(
    app: FastAPI, uploader: User, make_user: MakeUser
) -> None:
    with app.state.sessionmaker() as db:
        kind = media_service.create_type(db, "Cảnh", None)
    manager = make_user(roles=(_role(app, "media.view", "media.upload", "media.manage"),))
    plain = _post(app, _upload_url(app, uploader) + f"?type_id={kind.id}").json()
    other = (FIXTURES / "bars.png").read_bytes()
    managed = (
        TestClient(app)
        .post(
            _upload_url(app, manager) + f"?type_id={kind.id}",
            files={"file": ("bars.png", other, "image/png")},
        )
        .json()
    )
    with app.state.sessionmaker() as db:
        assert db.get(MediaItem, plain["media_id"]).type_id is None  # type: ignore[union-attr]
        assert db.get(MediaItem, managed["media_id"]).type_id == kind.id  # type: ignore[union-attr]


def test_download_needs_a_good_ticket_and_the_view_permission(
    app: FastAPI, uploader: User, make_user: MakeUser, fake_clock: FakeClock
) -> None:
    item = _post(app, _upload_url(app, uploader)).json()
    client = TestClient(app)
    ok = client.get(_download_url(app, uploader, item["media_id"]))
    blind = make_user(roles=(_role(app, "mcp.use"),))
    refused = client.get(_download_url(app, blind, item["media_id"]))
    missing = client.get(_download_url(app, uploader, 999_999))
    url = _download_url(app, uploader, item["media_id"])
    fake_clock.advance(minutes=15)
    expired = client.get(url)

    assert ok.status_code == 200
    assert ok.content == PHOTO
    assert "attachment" in ok.headers["content-disposition"]
    assert refused.status_code == 403
    assert refused.json() == {"detail": "Bạn không còn quyền xem kho media."}
    assert missing.status_code == 404
    assert expired.status_code == 403


def test_link_lifetimes(app: FastAPI) -> None:
    assert timedelta(minutes=10) == tickets.UPLOAD_LIFETIME
    assert timedelta(minutes=15) == tickets.DOWNLOAD_LIFETIME
