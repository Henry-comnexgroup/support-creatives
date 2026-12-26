"""muse-bridge B6: the Gmail picker in the chat header."""

from collections.abc import Callable
from datetime import timedelta
from html import unescape

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.chat.service import create_conversation
from app.modules.gmail_accounts.models import GmailAccount
from app.modules.identity import clock
from app.modules.identity.models import User
from app.modules.muse_bridge.models import MuseConversation
from app.modules.muse_login.models import MuseAccountRow
from app.modules.profiles.models import ProfileGmailAccount
from app.web.render import LOCAL_TZ
from tests.integration.chat.conftest import member
from tests.integration.muse_bridge.conftest import add_muse_gmail


def _picker(client: TestClient, conversation_id: int) -> str:
    response = client.get(f"/muse/conversations/{conversation_id}/picker")
    assert response.status_code == 200
    return response.text


def test_the_chat_header_loads_the_picker(
    muse_on: FastAPI, client_as: Callable[[User], TestClient], db: Session
) -> None:
    owner = member(muse_on)
    conversation = create_conversation(db, owner.id)

    html = client_as(owner).get(f"/chat/{conversation.id}").text

    assert f'hx-get="/muse/conversations/{conversation.id}/picker"' in html


def test_gmails_are_listed_with_their_state(muse_on: FastAPI, client_as, db: Session) -> None:
    owner = member(muse_on)
    conversation = create_conversation(db, owner.id)
    now = clock.now()
    add_muse_gmail(muse_on, "a@gmail.com", state="live")
    add_muse_gmail(muse_on, "b@gmail.com", state="none")
    add_muse_gmail(muse_on, "c@gmail.com", state="expired")
    add_muse_gmail(muse_on, "d@gmail.com", state="login_failed", message="sai mật khẩu")
    add_muse_gmail(muse_on, "e@gmail.com", blocked_until=now + timedelta(days=3), block_kind="week")

    html = _picker(client_as(owner), conversation.id)

    assert "a@gmail.com · sẵn sàng" in html
    assert "b@gmail.com · chưa có cookie" in html
    assert "c@gmail.com · cookie hết hạn" in html
    assert "d@gmail.com · đăng nhập lỗi: sai mật khẩu" in html
    assert "e@gmail.com · hết lượt tuần tới" in html
    assert '<option value="">Không gửi Muse</option>' in html


def test_picking_a_gmail_and_ratio_is_saved(
    muse_on: FastAPI, client_as, db: Session, logins
) -> None:
    owner = member(muse_on)
    conversation = create_conversation(db, owner.id)
    gid = add_muse_gmail(muse_on, "a@gmail.com")
    client = client_as(owner)

    response = client.post(
        f"/muse/conversations/{conversation.id}",
        data={"gmail_account_id": str(gid), "ratio": "16:9"},
    )

    assert response.status_code == 200
    db.expire_all()
    row = db.get(MuseConversation, conversation.id)
    assert (row.gmail_account_id, row.ratio) == (gid, "16:9")
    assert f'<option value="{gid}" selected>' in response.text
    assert logins == []  # already live: no login

    client.post(
        f"/muse/conversations/{conversation.id}", data={"gmail_account_id": "", "ratio": "9:16"}
    )
    db.expire_all()
    assert db.get(MuseConversation, conversation.id).gmail_account_id is None


def test_a_new_conversation_makes_videos(muse_on: FastAPI, client_as, db: Session) -> None:
    owner = member(muse_on)
    conversation = create_conversation(db, owner.id)

    html = _picker(client_as(owner), conversation.id)

    assert 'aria-label="Loại Muse"' in html
    assert '<option value="video" selected>Video</option>' in html
    assert '<option value="image">Ảnh</option>' in html


def test_picking_the_kind_is_saved_and_kept_when_not_sent(
    muse_on: FastAPI, client_as, db: Session, logins
) -> None:
    owner = member(muse_on)
    conversation = create_conversation(db, owner.id)
    gid = add_muse_gmail(muse_on, "a@gmail.com")
    client = client_as(owner)

    response = client.post(
        f"/muse/conversations/{conversation.id}",
        data={"gmail_account_id": str(gid), "ratio": "9:16", "kind": "image"},
    )
    assert response.status_code == 200
    assert '<option value="image" selected>Ảnh</option>' in response.text
    db.expire_all()
    assert db.get(MuseConversation, conversation.id).kind == "image"
    assert '<option value="image" selected>Ảnh</option>' in _picker(client, conversation.id)

    client.post(  # a caller that does not send the kind keeps the stored one
        f"/muse/conversations/{conversation.id}",
        data={"gmail_account_id": str(gid), "ratio": "1:1"},
    )
    db.expire_all()
    row = db.get(MuseConversation, conversation.id)
    assert (row.kind, row.ratio) == ("image", "1:1")


def test_picking_a_gmail_without_a_live_cookie_starts_its_login(
    muse_on: FastAPI, client_as, db: Session, logins
) -> None:
    owner = member(muse_on)
    conversation = create_conversation(db, owner.id)
    gid = add_muse_gmail(muse_on, state="none")

    client_as(owner).post(
        f"/muse/conversations/{conversation.id}",
        data={"gmail_account_id": str(gid), "ratio": "9:16"},
    )

    assert logins == [gid]


def test_while_logging_in_the_picker_says_so_and_asks_again(
    muse_on: FastAPI, client_as, db: Session, monkeypatch
) -> None:
    owner = member(muse_on)
    conversation = create_conversation(db, owner.id)
    gid = add_muse_gmail(muse_on, "a@gmail.com", state="none")
    db.add(MuseConversation(conversation_id=conversation.id, gmail_account_id=gid))
    db.commit()
    monkeypatch.setattr("app.modules.muse_login.service.login_running", lambda g: g == gid)

    html = _picker(client_as(owner), conversation.id)

    assert "a@gmail.com · đang đăng nhập…" in html
    assert 'hx-trigger="every 2s"' in html


def test_a_login_waiting_for_its_turn_says_so(
    muse_on: FastAPI, client_as, db: Session, monkeypatch
) -> None:
    """antidetect-audit T15: password logins take turns, 60 s apart; the picker says it waits."""
    owner = member(muse_on)
    conversation = create_conversation(db, owner.id)
    gid = add_muse_gmail(muse_on, "a@gmail.com", state="none")
    db.add(MuseConversation(conversation_id=conversation.id, gmail_account_id=gid))
    db.commit()
    monkeypatch.setattr("app.modules.muse_login.service.login_running", lambda g: g == gid)
    monkeypatch.setattr("app.modules.muse_login.service.login_waiting", lambda g: g == gid)

    html = _picker(client_as(owner), conversation.id)

    assert "a@gmail.com · đang chờ lượt đăng nhập…" in html
    assert 'hx-trigger="every 2s"' in html


def test_a_login_that_ends_during_the_request_keeps_the_picker_asking(
    muse_on: FastAPI, client_as, db: Session, monkeypatch
) -> None:
    """D39 (L10): the login saves its cookies and ends between the picker's reads (bench
    2026-12-26, Gmail #11): the picker still says it is logging in and asks again, so the next
    answer is right."""
    owner = member(muse_on)
    conversation = create_conversation(db, owner.id)
    gid = add_muse_gmail(muse_on, "a@gmail.com", state="none")
    db.add(MuseConversation(conversation_id=conversation.id, gmail_account_id=gid))
    db.commit()
    answers = iter([True])  # running at the first question, done at every later one
    monkeypatch.setattr(
        "app.modules.muse_login.service.login_running", lambda g: g == gid and next(answers, False)
    )

    html = _picker(client_as(owner), conversation.id)

    assert "a@gmail.com · đang đăng nhập…" in html
    assert "· chưa có cookie" not in html
    assert 'hx-trigger="every 2s"' in html

    with muse_on.state.sessionmaker() as other:
        other.get(MuseAccountRow, gid).state = "live"
        other.commit()
    html = _picker(client_as(owner), conversation.id)

    assert "a@gmail.com · sẵn sàng" in html
    assert 'hx-trigger="every 2s"' not in html


def test_a_resting_gmail_can_be_picked_with_a_warning(
    muse_on: FastAPI, client_as, db: Session, logins
) -> None:
    owner = member(muse_on)
    conversation = create_conversation(db, owner.id)
    gid = add_muse_gmail(
        muse_on, "e@gmail.com", blocked_until=clock.now() + timedelta(hours=2), block_kind="time"
    )

    html = (
        client_as(owner)
        .post(
            f"/muse/conversations/{conversation.id}",
            data={"gmail_account_id": str(gid), "ratio": "9:16"},
        )
        .text
    )

    assert "e@gmail.com đang hết lượt tới" in html
    assert "gửi sẽ báo lỗi ngay" in html


def test_bad_choices_are_refused(muse_on: FastAPI, client_as, db: Session) -> None:
    owner = member(muse_on)
    conversation = create_conversation(db, owner.id)
    client = client_as(owner)

    bad_ratio = client.post(
        f"/muse/conversations/{conversation.id}", data={"gmail_account_id": "", "ratio": "4:5"}
    )
    missing = client.post(
        f"/muse/conversations/{conversation.id}", data={"gmail_account_id": "999", "ratio": "9:16"}
    )

    bad_kind = client.post(
        f"/muse/conversations/{conversation.id}",
        data={"gmail_account_id": "", "ratio": "9:16", "kind": "gif"},
    )

    assert bad_ratio.status_code == 422 and "Khung chỉ nhận" in bad_ratio.text
    assert bad_kind.status_code == 422 and "Loại chỉ nhận Video hoặc Ảnh" in bad_kind.text
    assert missing.status_code == 422 and "không dùng được cho Muse" in missing.text


def test_without_a_token_the_picker_says_tool_muse_is_not_set_up(
    app: FastAPI, client_as, db: Session
) -> None:
    owner = member(app)
    conversation = create_conversation(db, owner.id)
    client = client_as(owner)

    assert "Chưa cấu hình tool-muse" in _picker(client, conversation.id)
    assert (
        client.post(f"/muse/conversations/{conversation.id}", data={"ratio": "9:16"}).status_code
        == 409
    )


def test_permissions_and_ownership(muse_on: FastAPI, client_as, make_user, db: Session) -> None:
    owner = member(muse_on)
    conversation = create_conversation(db, owner.id)
    stranger = client_as(member(muse_on))
    no_muse = client_as(make_user(roles=()))

    assert stranger.get(f"/muse/conversations/{conversation.id}/picker").status_code == 404
    assert no_muse.get(f"/muse/conversations/{conversation.id}/picker").status_code == 403
    assert (
        no_muse.post(f"/muse/conversations/{conversation.id}", data={"ratio": "9:16"}).status_code
        == 403
    )


def _second_gmail_in_the_profile_of(app: FastAPI, gmail_id: int, email: str) -> str:
    """Put another Gmail in the profile holding `gmail_id`; return that profile's name."""
    with app.state.sessionmaker() as db:
        link = db.scalars(
            select(ProfileGmailAccount).where(ProfileGmailAccount.gmail_account_id == gmail_id)
        ).one()
        other = GmailAccount(email=email, password_encrypted="x", status="active")
        db.add(other)
        db.flush()
        db.add(ProfileGmailAccount(profile_id=link.profile_id, gmail_account_id=other.id))
        db.commit()
        return link.profile.name


def test_gmails_that_cannot_be_used_are_shown_greyed_out_with_the_reason(
    muse_on: FastAPI, client_as, db: Session
) -> None:
    owner = member(muse_on)
    conversation = create_conversation(db, owner.id)
    add_muse_gmail(muse_on, "ok@gmail.com")
    shared = add_muse_gmail(muse_on, "a@gmail.com")
    profile = _second_gmail_in_the_profile_of(muse_on, shared, "b@gmail.com")
    locked = add_muse_gmail(muse_on, "c@gmail.com")
    with muse_on.state.sessionmaker() as s:
        s.get(GmailAccount, locked).status = "disabled"
        s.add(GmailAccount(email="loose@gmail.com", password_encrypted="x", status="active"))
        s.commit()
    client = client_as(owner)

    html = unescape(_picker(client, conversation.id))

    assert "ok@gmail.com · sẵn sàng" in html
    assert '<optgroup label="Không dùng được cho Muse">' in html
    reason = f"Profile {profile} có 2 Gmail; Muse cần mỗi profile 1 Gmail"
    assert f'<option value="{shared}" disabled>a@gmail.com — {reason}</option>' in html
    assert f"b@gmail.com — {reason}" in html
    assert f'<option value="{locked}" disabled>c@gmail.com — đang ở trạng thái "Bị khóa";' in html
    assert "loose@gmail.com" not in html  # outside every profile: never usable, not listed
    assert "Chưa có Gmail nào dùng được" not in html

    picked = client.post(
        f"/muse/conversations/{conversation.id}",
        data={"gmail_account_id": str(shared), "ratio": "9:16"},
    )
    assert picked.status_code == 422
    assert f"Gmail này không dùng được cho Muse: {reason}" in unescape(picked.text)


def test_with_no_usable_gmail_the_picker_says_what_muse_needs(
    muse_on: FastAPI, client_as, db: Session
) -> None:
    owner = member(muse_on)
    conversation = create_conversation(db, owner.id)
    client = client_as(owner)
    needs = (
        'Chưa có Gmail nào dùng được cho Muse: cần Gmail "Chưa dùng" hoặc "Đang dùng", '
        "một mình trong một profile có proxy.</p>"
    )
    see_why = "Chưa có Gmail nào dùng được cho Muse; lý do ghi trong ô chọn.</p>"

    empty = unescape(_picker(client, conversation.id))
    shared = add_muse_gmail(muse_on, "a@gmail.com")
    _second_gmail_in_the_profile_of(muse_on, shared, "b@gmail.com")
    held = unescape(_picker(client, conversation.id))

    assert needs in empty and "optgroup" not in empty
    assert see_why in held and needs not in held  # the reasons are in the list: keep it short


def test_a_saved_gmail_that_became_unusable_stays_selected_with_the_reason(
    muse_on: FastAPI, client_as, db: Session
) -> None:
    owner = member(muse_on)
    conversation = create_conversation(db, owner.id)
    gid = add_muse_gmail(muse_on, "a@gmail.com")
    db.add(MuseConversation(conversation_id=conversation.id, gmail_account_id=gid))
    db.commit()
    profile = _second_gmail_in_the_profile_of(muse_on, gid, "b@gmail.com")

    html = unescape(_picker(client_as(owner), conversation.id))

    assert f'<option value="{gid}" disabled selected>a@gmail.com — Profile {profile} có 2' in html
    assert (
        f"Gmail đã chọn không còn dùng được cho Muse: Profile {profile} có 2 Gmail; "
        "Muse cần mỗi profile 1 Gmail" in html
    )


def test_option_texts_are_short_and_keep_the_whole_state_in_the_title(
    muse_on: FastAPI, client_as, db: Session
) -> None:
    owner = member(muse_on)
    conversation = create_conversation(db, owner.id)
    until = clock.now() + timedelta(days=3)
    day = until.astimezone(LOCAL_TZ).strftime("%d/%m")
    add_muse_gmail(muse_on, "d@gmail.com", state="login_failed", message="sai mật khẩu")
    add_muse_gmail(muse_on, "e@gmail.com", blocked_until=until, block_kind="week")

    html = unescape(_picker(client_as(owner), conversation.id))

    assert f">e@gmail.com · hết lượt tới {day}</option>" in html
    assert 'title="e@gmail.com · hết lượt tuần tới ' in html
    assert ">d@gmail.com · đăng nhập lỗi</option>" in html
    assert 'title="d@gmail.com · đăng nhập lỗi: sai mật khẩu"' in html


def test_an_image_conversation_says_a_video_quota_does_not_stop_images(
    muse_on: FastAPI, client_as, db: Session
) -> None:
    owner = member(muse_on)
    conversation = create_conversation(db, owner.id)
    gid = add_muse_gmail(
        muse_on, "e@gmail.com", blocked_until=clock.now() + timedelta(days=3), block_kind="week"
    )
    db.add(MuseConversation(conversation_id=conversation.id, gmail_account_id=gid, kind="image"))
    db.commit()

    html = _picker(client_as(owner), conversation.id)

    assert "e@gmail.com hết lượt video tuần tới" in html
    assert "tạo ảnh vẫn được" in html
    assert "gửi sẽ báo lỗi ngay" not in html


def test_a_gmail_meta_holds_is_greyed_out_as_verify(
    muse_on: FastAPI, client_as, db: Session
) -> None:
    owner = member(muse_on)
    conversation = create_conversation(db, owner.id)
    held = add_muse_gmail(muse_on, "held@gmail.com")
    with muse_on.state.sessionmaker() as s:
        s.get(GmailAccount, held).status = "verify"
        s.commit()

    html = unescape(_picker(client_as(owner), conversation.id))

    expected = f'<option value="{held}" disabled>held@gmail.com — đang ở trạng thái "Cần xác minh";'
    assert expected in html
