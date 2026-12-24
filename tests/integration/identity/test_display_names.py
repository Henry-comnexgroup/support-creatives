from sqlalchemy.orm import Session

from app.modules.identity import service_users
from tests.conftest import MakeUser


def test_display_names_maps_ids_to_names(db: Session, make_user: MakeUser) -> None:
    ann = make_user(name="Nguyễn Văn An")
    binh = make_user(name="Trần Bình")

    assert service_users.display_names(db, [ann.id, binh.id]) == {
        ann.id: "Nguyễn Văn An",
        binh.id: "Trần Bình",
    }


def test_unknown_ids_are_left_out_and_duplicates_are_fine(db: Session, make_user: MakeUser) -> None:
    ann = make_user(name="Nguyễn Văn An")

    assert service_users.display_names(db, [ann.id, ann.id, 99999]) == {ann.id: "Nguyễn Văn An"}


def test_no_ids_means_no_query_and_an_empty_result(db: Session) -> None:
    assert service_users.display_names(db, []) == {}
