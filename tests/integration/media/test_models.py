import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.identity.models import Permission, Role
from app.modules.identity.service_roles import effective_permissions
from tests.conftest import MakeUser
from tests.integration.media.conftest import add_item


def test_defaults(db: Session) -> None:
    item = add_item(db)

    assert item.thumb_status == "pending"
    assert item.thumb_format is None
    assert item.width is None and item.height is None and item.duration_ms is None
    assert item.created_by_id is None
    assert item.created_at is not None


def test_the_same_content_is_stored_once(db: Session) -> None:
    first = add_item(db)

    with pytest.raises(IntegrityError):
        add_item(db, "khác tên.jpg", sha256=first.sha256)


@pytest.mark.parametrize(
    "values",
    [
        {"kind": "audio"},
        {"thumb_status": "done"},
        {"thumb_format": "png"},
        {"source": "email"},
        {"size_bytes": -1},
    ],
)
def test_values_outside_their_lists_are_refused_by_the_database(
    db: Session, values: dict[str, object]
) -> None:
    with pytest.raises(IntegrityError):
        add_item(db, **values)


def test_members_may_view_and_upload_media_by_default(db: Session, make_user: MakeUser) -> None:
    member = db.scalars(select(Role).where(Role.key == "member")).one()
    ordinary = make_user(roles=("member",))

    assert db.get(Permission, "media.view") is not None
    assert db.get(Permission, "media.upload") is not None
    assert {"media.view", "media.upload"} <= {p.key for p in member.permissions}
    assert {"media.view", "media.upload"} <= set(effective_permissions(ordinary))
