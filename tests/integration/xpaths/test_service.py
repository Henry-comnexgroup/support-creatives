from datetime import UTC, datetime

import pytest
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.identity import clock
from app.modules.identity.models import User
from app.modules.xpaths import service
from app.modules.xpaths.models import XPath, XPathCode, XPathRevision
from app.modules.xpaths.service import (
    RevisionNotFound,
    XPathFilter,
    XPathForm,
    XPathFormError,
    XPathNotFound,
)
from app.modules.xpaths.validation import XPathCodeError
from tests.conftest import MakeUser
from tests.integration.xpaths.conftest import EMAIL_INPUT, add_xpath, seed_xpath

CODE = "gmail.login.email_input"


def make(db: Session, actor: User, code: str = CODE, value: str = EMAIL_INPUT, **extra: str):  # type: ignore[no-untyped-def]
    """An XPath stored under a fixed code (create_xpath makes its own codes)."""
    return seed_xpath(db, actor, code, value, extra.get("description", ""))


def create(
    db: Session, actor: User, group: str = "gmail", description: str = "Ô nhập email", **v: str
):  # type: ignore[no-untyped-def]
    return service.create_xpath(
        db, actor, XPathForm(group, v.get("value", EMAIL_INPUT), description)
    )


def revisions(db: Session, xpath: XPath) -> list[str]:
    stmt = select(XPathRevision.value).where(XPathRevision.xpath_id == xpath.id)
    return list(db.scalars(stmt.order_by(XPathRevision.id)))


def later(monkeypatch: pytest.MonkeyPatch, hour: int) -> datetime:
    moment = datetime(2026, 12, 25, hour, tzinfo=UTC)
    monkeypatch.setattr(clock, "now", lambda: moment)
    return moment


# ---------- create ----------


def test_create_stores_the_first_revision_and_who_made_it(db: Session, admin: User) -> None:
    xpath = create(db, admin, description="Ô nhập email")

    assert (xpath.code, xpath.value, xpath.description) == (
        "gmail.o_nhap_email",
        EMAIL_INPUT,
        "Ô nhập email",
    )
    assert xpath.updated_by_id == admin.id and xpath.group == "gmail"
    (revision,) = db.scalars(select(XPathRevision)).all()
    assert (revision.value, revision.changed_by_id) == (EMAIL_INPUT, admin.id)
    assert db.scalars(select(XPathCode.code)).all() == ["gmail.o_nhap_email"]


def test_group_description_and_value_are_trimmed(db: Session, admin: User) -> None:
    xpath = create(db, admin, group="  gmail \n", description="  Nút tiếp theo ", value=" //b  ")

    assert (xpath.code, xpath.value, xpath.description) == (
        "gmail.nut_tiep_theo",
        "//b",
        "Nút tiếp theo",
    )


def test_the_same_group_and_description_get_numbered_codes(db: Session, admin: User) -> None:
    codes = [create(db, admin).code for _ in range(3)]

    assert codes == ["gmail.o_nhap_email", "gmail.o_nhap_email_2", "gmail.o_nhap_email_3"]


def test_a_deleted_code_is_never_issued_again(db: Session, admin: User) -> None:
    create(db, admin)
    second = create(db, admin)
    service.delete_xpath(db, second)

    third = create(db, admin)

    assert second.code == "gmail.o_nhap_email_2" and third.code == "gmail.o_nhap_email_3"
    assert "gmail.o_nhap_email_2" in db.scalars(select(XPathCode.code)).all()


def test_the_first_code_of_a_deleted_xpath_is_not_reused_either(db: Session, admin: User) -> None:
    first = create(db, admin)
    service.delete_xpath(db, first)

    assert create(db, admin).code == "gmail.o_nhap_email_2"


def test_a_code_taken_meanwhile_moves_on_to_the_next(
    db: Session, admin: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    make(db, admin, code="gmail.o_nhap_email")
    real = service.propose_code
    asked: list[str] = []

    def stale_first(db: Session, group: str, description: str) -> str:
        asked.append("x")
        # the first answer was true a moment ago; another admin has taken it since
        return "gmail.o_nhap_email" if len(asked) == 1 else real(db, group, description)

    monkeypatch.setattr(service, "propose_code", stale_first)

    xpath = create(db, admin)

    assert xpath.code == "gmail.o_nhap_email_2" and len(asked) == 2
    assert len(db.scalars(select(XPath)).all()) == 2


def test_it_gives_up_after_many_collisions_and_stores_nothing(
    db: Session, admin: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    make(db, admin, code="gmail.o_nhap_email")
    monkeypatch.setattr(service, "propose_code", lambda *_: "gmail.o_nhap_email")

    with pytest.raises(XPathFormError) as error:
        create(db, admin)

    assert "group" in error.value.errors
    assert len(db.scalars(select(XPath)).all()) == 1


def test_a_code_in_xpaths_but_not_in_the_register_is_still_skipped(
    db: Session, admin: User
) -> None:
    db.add(XPath(code="gmail.o_nhap_email", value="//a"))
    db.commit()

    assert service.propose_code(db, "gmail", "Ô nhập email") == "gmail.o_nhap_email_2"


def test_propose_code_changes_nothing(db: Session, admin: User) -> None:
    assert service.propose_code(db, "gmail", "Ô nhập email") == "gmail.o_nhap_email"
    assert db.scalar(select(XPathCode)) is None


def test_propose_code_refuses_a_bad_group(db: Session) -> None:
    with pytest.raises(XPathCodeError):
        service.propose_code(db, "Gmail", "x")


def test_a_generated_code_still_goes_through_validate_code(
    db: Session, admin: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "propose_code", lambda *_: "Sai.Ma")

    with pytest.raises(XPathFormError) as error:
        create(db, admin)

    assert "Mã định danh gồm chữ thường" in error.value.errors["group"]
    assert db.scalar(select(XPath)) is None and db.scalar(select(XPathCode)) is None


@pytest.mark.parametrize(
    ("values", "field", "message"),
    [
        ({"group": ""}, "group", "Nhập nhóm"),
        ({"group": "Gmail"}, "group", "Nhóm gồm chữ thường"),
        ({"group": "gmail.login"}, "group", "Nhóm gồm chữ thường"),
        ({"description": ""}, "description", "Nhập mô tả, mã định danh được sinh từ mô tả."),
        ({"description": "  "}, "description", "Nhập mô tả"),
        ({"value": ""}, "value", "Nhập giá trị XPath."),
        ({"value": "//div["}, "value", "Cú pháp XPath không đúng"),
        ({"value": "//a[lower-case(.)='x']"}, "value", "Hàm lower-case()"),
        ({"description": "x" * 501}, "description", "Mô tả tối đa 500 ký tự."),
    ],
)
def test_validation_errors_per_field_and_nothing_is_stored(
    db: Session, admin: User, values: dict[str, str], field: str, message: str
) -> None:
    form = XPathForm(**({"group": "gmail", "value": EMAIL_INPUT, "description": "Ô"} | values))

    with pytest.raises(XPathFormError) as error:
        service.create_xpath(db, admin, form)

    assert message in error.value.errors[field]
    assert db.scalar(select(XPath)) is None and db.scalar(select(XPathRevision)) is None
    assert db.scalar(select(XPathCode)) is None


def test_every_error_is_reported_at_once(db: Session, admin: User) -> None:
    with pytest.raises(XPathFormError) as error:
        service.create_xpath(db, admin, XPathForm("Sai", "//div[", ""))

    assert set(error.value.errors) == {"group", "value", "description"}


# ---------- update ----------


def test_changing_the_value_is_seen_at_once_and_adds_a_revision(
    db: Session, admin: User, make_user: MakeUser, monkeypatch: pytest.MonkeyPatch
) -> None:
    xpath = make(db, admin)
    other = make_user(name="Người Khác", roles=("admin",))
    moment = later(monkeypatch, 15)

    changed = service.update_xpath(
        db, other, xpath, XPathForm("", "//input[@name='identifier']", "")
    )

    assert changed is True
    assert service.get_xpath(db, CODE) == "//input[@name='identifier']"
    assert revisions(db, xpath) == [EMAIL_INPUT, "//input[@name='identifier']"]
    assert (xpath.updated_by_id, xpath.updated_at) == (other.id, moment)
    assert (
        db.scalars(select(XPathRevision).order_by(XPathRevision.id.desc())).first().changed_by_id
        == other.id
    )  # type: ignore[union-attr]


def test_changing_only_the_description_adds_no_revision(
    db: Session, admin: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    xpath = make(db, admin)
    moment = later(monkeypatch, 16)

    changed = service.update_xpath(db, admin, xpath, XPathForm("", EMAIL_INPUT, "Mô tả mới"))

    assert changed is True and xpath.description == "Mô tả mới"
    assert revisions(db, xpath) == [EMAIL_INPUT] and xpath.updated_at == moment


def test_saving_the_same_thing_changes_nothing(
    db: Session, admin: User, make_user: MakeUser, monkeypatch: pytest.MonkeyPatch
) -> None:
    xpath = make(db, admin, description="mô tả")
    before = xpath.updated_at
    later(monkeypatch, 17)

    changed = service.update_xpath(
        db, make_user(roles=("admin",)), xpath, XPathForm("", f"  {EMAIL_INPUT}  ", "mô tả")
    )

    assert changed is False and revisions(db, xpath) == [EMAIL_INPUT]
    assert xpath.updated_at == before and xpath.updated_by_id == admin.id


def test_the_code_never_changes(db: Session, admin: User) -> None:
    xpath = make(db, admin)

    service.update_xpath(db, admin, xpath, XPathForm("khac.ma", "//button", ""))

    assert xpath.code == CODE
    assert db.scalar(select(XPath).where(XPath.code == "khac.ma")) is None


def test_a_bad_value_on_edit_changes_nothing(db: Session, admin: User) -> None:
    xpath = make(db, admin, description="cũ")

    with pytest.raises(XPathFormError) as error:
        service.update_xpath(db, admin, xpath, XPathForm("", "//div[", "mới"))

    assert "value" in error.value.errors
    db.refresh(xpath)
    assert (xpath.value, xpath.description) == (EMAIL_INPUT, "cũ") and revisions(db, xpath) == [
        EMAIL_INPUT
    ]


# ---------- history and revert ----------


def test_list_revisions_newest_first_with_names_and_the_current_one_marked(
    db: Session, admin: User, make_user: MakeUser
) -> None:
    xpath = make(db, admin)
    second = make_user(name="Người Hai", roles=("admin",))
    service.update_xpath(db, second, xpath, XPathForm("", "//b", ""))
    service.update_xpath(db, admin, xpath, XPathForm("", "//c", ""))

    rows = service.list_revisions(db, xpath)

    assert [(r.value, r.changed_by, r.current) for r in rows] == [
        ("//c", "Quản Trị Viên", True),
        ("//b", "Người Hai", False),
        (EMAIL_INPUT, "Quản Trị Viên", False),
    ]


def test_list_revisions_is_limited_to_the_newest_fifty(db: Session, admin: User) -> None:
    xpath = make(db, admin)
    for n in range(60):
        service.update_xpath(db, admin, xpath, XPathForm("", f"//a[{n + 1}]", ""))

    rows = service.list_revisions(db, xpath)

    assert len(rows) == 50 and rows[0].value == "//a[60]" and rows[0].current


def test_a_revision_of_a_removed_user_shows_a_dash(
    db: Session, admin: User, make_user: MakeUser
) -> None:
    from sqlalchemy import text

    leaver = make_user(name="Đã Nghỉ", roles=("admin",))
    xpath = make(db, leaver)
    db.execute(text("DELETE FROM users WHERE id = :id"), {"id": leaver.id})
    db.commit()

    assert service.list_revisions(db, xpath)[0].changed_by == "—"


def test_revert_puts_an_old_value_back_and_keeps_every_revision(db: Session, admin: User) -> None:
    xpath = make(db, admin)
    service.update_xpath(db, admin, xpath, XPathForm("", "//b", ""))
    service.update_xpath(db, admin, xpath, XPathForm("", "//c", ""))
    first = db.scalars(select(XPathRevision).order_by(XPathRevision.id)).first()

    changed = service.revert_xpath(db, admin, xpath, first.id)  # type: ignore[union-attr]

    assert changed is True and service.get_xpath(db, CODE) == EMAIL_INPUT
    assert revisions(db, xpath) == [EMAIL_INPUT, "//b", "//c", EMAIL_INPUT]
    assert service.list_revisions(db, xpath)[0].current


def test_reverting_to_the_value_in_use_changes_nothing(db: Session, admin: User) -> None:
    xpath = make(db, admin)
    current = db.scalars(select(XPathRevision)).one()

    assert service.revert_xpath(db, admin, xpath, current.id) is False
    assert revisions(db, xpath) == [EMAIL_INPUT]


def test_a_revision_of_another_xpath_is_not_found(db: Session, admin: User) -> None:
    mine = make(db, admin)
    other = make(db, admin, code="gmail.login.next", value="//button")
    foreign = db.scalars(select(XPathRevision).where(XPathRevision.xpath_id == other.id)).one()

    with pytest.raises(RevisionNotFound):
        service.revert_xpath(db, admin, mine, foreign.id)
    with pytest.raises(RevisionNotFound):
        service.revert_xpath(db, admin, mine, 99999)


def test_a_stored_value_that_is_no_longer_valid_is_not_put_back(db: Session, admin: User) -> None:
    xpath = make(db, admin)
    broken = XPathRevision(xpath_id=xpath.id, value="//a[lower-case(.)='x']")
    db.add(broken)
    db.commit()

    with pytest.raises(XPathFormError) as error:
        service.revert_xpath(db, admin, xpath, broken.id)

    assert "Hàm lower-case()" in error.value.errors["value"] and xpath.value == EMAIL_INPUT


# ---------- delete ----------


def test_deleting_an_xpath_deletes_its_history(db: Session, admin: User) -> None:
    gone = make(db, admin)
    kept = make(db, admin, code="gmail.login.next", value="//button")
    service.update_xpath(db, admin, gone, XPathForm("", "//b", ""))

    service.delete_xpath(db, gone)

    assert [x.code for x in db.scalars(select(XPath))] == ["gmail.login.next"]
    assert [r.xpath_id for r in db.scalars(select(XPathRevision))] == [kept.id]


# ---------- what the code calls ----------


def test_get_xpath(db: Session, admin: User) -> None:
    make(db, admin)

    assert service.get_xpath(db, CODE) == EMAIL_INPUT


def test_get_xpath_of_an_unknown_code_names_it(db: Session) -> None:
    with pytest.raises(XPathNotFound, match=r"khong\.co") as error:
        service.get_xpath(db, "khong.co")

    assert error.value.codes == ["khong.co"]


def test_get_xpaths_returns_everything_asked_for(db: Session, admin: User) -> None:
    make(db, admin)
    make(db, admin, code="gmail.login.next", value="//button")

    assert service.get_xpaths(db, [CODE, "gmail.login.next", CODE]) == {
        CODE: EMAIL_INPUT,
        "gmail.login.next": "//button",
    }
    assert service.get_xpaths(db, []) == {}


def test_get_xpaths_names_every_missing_code(db: Session, admin: User) -> None:
    make(db, admin)

    with pytest.raises(XPathNotFound) as error:
        service.get_xpaths(db, ["a.mot", CODE, "b.hai", "a.mot"])

    assert error.value.codes == ["a.mot", "b.hai"]
    assert "a.mot" in str(error.value) and "b.hai" in str(error.value)


# ---------- listing ----------


@pytest.fixture
def pool(app: FastAPI, admin: User) -> None:
    add_xpath(app, admin, "gmail.login.email_input", EMAIL_INPUT, "Ô nhập địa chỉ email")
    add_xpath(app, admin, "gmail.login.next", "//button[.='Tiếp theo']", "")
    add_xpath(app, admin, "youtube.studio.upload", "//ytcp-button[@id='upload']", "Nút Tải lên")


def codes(db: Session, **filters: str) -> list[str]:
    return [x.code for x in service.list_xpaths(db, XPathFilter(**filters)).items]


def test_list_is_sorted_by_code(db: Session, pool: None) -> None:
    assert codes(db) == ["gmail.login.email_input", "gmail.login.next", "youtube.studio.upload"]


def test_search_covers_code_description_and_value_without_accents(db: Session, pool: None) -> None:
    assert codes(db, q="STUDIO") == ["youtube.studio.upload"]
    assert codes(db, q="dia chi") == ["gmail.login.email_input"]
    assert codes(db, q="tai len") == ["youtube.studio.upload"]
    assert codes(db, q="tiep theo") == ["gmail.login.next"]
    assert codes(db, q="khong co") == []


def test_search_treats_percent_and_underscore_literally(db: Session, pool: None) -> None:
    assert codes(db, q="%") == []
    assert codes(db, q="email_input") == ["gmail.login.email_input"]
    assert codes(db, q="email.input") == []


def test_filter_by_group(db: Session, pool: None) -> None:
    assert codes(db, group="youtube") == ["youtube.studio.upload"]
    assert len(codes(db, group="gmail")) == 2
    assert codes(db, group="gma") == []  # a group is a whole first part, not a prefix of it
    assert codes(db, group="gmail", q="next") == ["gmail.login.next"]


def test_groups_are_the_distinct_first_parts(db: Session, pool: None) -> None:
    assert service.groups(db) == ["gmail", "youtube"]


def test_filter_params_round_trip() -> None:
    assert XPathFilter("a", "gmail").params() == {"q": "a", "group": "gmail"}


def test_updater_names_for_the_listed_page(db: Session, admin: User, pool: None) -> None:
    page = service.list_xpaths(db, XPathFilter())

    assert service.updater_names(db, page.items) == {admin.id: "Quản Trị Viên"}
