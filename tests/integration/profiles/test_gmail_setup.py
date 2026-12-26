"""D34: the "Profile và proxy" part of the Thêm tài khoản form."""

import json
from collections.abc import Callable
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.gmail_accounts.models import GmailAccount
from app.modules.profiles.models import Profile, ProfileGmailAccount
from app.modules.proxies import checker
from app.modules.proxies.checker import CheckResult
from app.modules.proxies.models import Proxy
from tests.integration.profiles.conftest import (
    FakeGenerator,
    add_gmail,
    add_profile,
    add_proxy,
    link,
)
from tests.support import proxies as servers

PASSES = CheckResult(ok=True, exit_ip="203.0.113.5", country_code="US", latency_ms=5)


@pytest.fixture(autouse=True)
def fake_generator(app: FastAPI, generator: FakeGenerator) -> None:
    app.state.fingerprint_generator = generator


@pytest.fixture
def checks(monkeypatch: pytest.MonkeyPatch) -> dict[str, CheckResult]:
    """Answers for proxy checks by host; hosts not listed pass."""
    answers: dict[str, CheckResult] = {}

    async def fake(proxy_url: str | None, **_kwargs: Any) -> CheckResult:
        host = (proxy_url or "").rsplit("@", 1)[-1].split("://")[-1].split(":")[0]
        return answers.get(host, PASSES)

    monkeypatch.setattr(checker, "check", fake)
    return answers


def toast_of(response: Any) -> dict[str, Any]:
    return json.loads(response.headers["HX-Trigger"])["sc:toast"]


def new(**fields: str) -> dict[str, str]:
    base = {
        "email": "a@gmail.com",
        "password": "mat-khau-1",
        "status": "new",
        "setup_shown": "1",
        "auto_profile": "1",
        "proxy_mode": "auto",
    }
    return base | fields


def account_profile(db: Session, email: str = "a@gmail.com") -> Profile | None:
    db.expire_all()
    stmt = (
        select(Profile)
        .join(ProfileGmailAccount, ProfileGmailAccount.profile_id == Profile.id)
        .join(GmailAccount, GmailAccount.id == ProfileGmailAccount.gmail_account_id)
        .where(GmailAccount.email == email)
    )
    return db.scalar(stmt)


def accounts(db: Session) -> list[str]:
    db.expire_all()
    return list(db.scalars(select(GmailAccount.email)))


# ---------- the panel ----------


def test_the_add_panel_has_the_part_switched_on(client: TestClient) -> None:
    page = client.get("/gmail/new").text
    assert "Profile và proxy" in page
    assert 'name="auto_profile" value="1" checked' in page
    assert 'name="proxy_mode" value="auto" checked' in page
    assert 'name="proxy_mode" value="pick"' in page
    assert 'name="proxy_mode" value="none"' in page
    assert 'data-picker="proxy"' in page


def test_the_edit_panel_has_no_part(client: TestClient, db: Session) -> None:
    client.post("/gmail", data=new(auto_profile=""))
    account_id = db.scalar(select(GmailAccount.id))
    assert "Profile và proxy" not in client.get(f"/gmail/{account_id}/edit").text


def test_without_profiles_manage_there_is_no_part(
    db: Session, client_with: Callable[..., TestClient]
) -> None:
    add_proxy(db, "10.0.0.1", status="ok")
    manager = client_with("gmail.view", "gmail.manage", "profiles.view")
    assert "Profile và proxy" not in manager.get("/gmail/new").text
    response = manager.post("/gmail", data=new())
    assert response.status_code == 200
    assert accounts(db) == ["a@gmail.com"]
    assert account_profile(db) is None


# ---------- the four choices ----------


def test_auto_picks_the_least_used_live_proxy(
    client: TestClient, db: Session, checks: dict[str, CheckResult]
) -> None:
    busy = add_proxy(db, "10.0.0.1", status="ok")
    idle = add_proxy(db, "10.0.0.2", status="ok")
    link(db, add_profile(db, "Máy khác", proxy_id=busy.id), add_gmail(db, "khac@gmail.com"))  # D35

    response = client.post("/gmail", data=new())

    assert response.status_code == 200
    profile = account_profile(db)
    assert profile is not None
    assert profile.name == "a@gmail.com"
    assert profile.os == "linux"
    assert profile.proxy_id == idle.id
    assert toast_of(response) == {
        "message": "Đã thêm tài khoản a@gmail.com · profile “a@gmail.com” · proxy US 203.0.113.5.",
        "tone": "success",
    }


def test_auto_skips_a_proxy_that_fails_its_check(
    client: TestClient, db: Session, checks: dict[str, CheckResult]
) -> None:
    add_proxy(db, "10.0.0.1", status="ok", latency_ms=10)
    second = add_proxy(db, "10.0.0.2", status="ok", latency_ms=50)
    checks["10.0.0.1"] = CheckResult(ok=False, error="Không kết nối được tới proxy")

    client.post("/gmail", data=new())

    assert account_profile(db).proxy_id == second.id  # type: ignore[union-attr]


def test_auto_without_a_live_proxy_warns(
    client: TestClient, db: Session, checks: dict[str, CheckResult]
) -> None:
    add_proxy(db, "10.0.0.1", status="error")

    response = client.post("/gmail", data=new())

    profile = account_profile(db)
    assert profile is not None
    assert profile.proxy_id is None
    toast = toast_of(response)
    assert toast["tone"] == "info"
    assert toast["message"] == (
        "Đã thêm tài khoản a@gmail.com · profile “a@gmail.com”. Chưa có proxy sống còn chỗ nên "
        "profile “a@gmail.com” chưa có proxy. Kiểm tra lại hoặc thêm proxy ở trang Proxy rồi bấm "
        "Gắn proxy."
    )


def test_pick_uses_the_chosen_proxy_even_when_it_failed(client: TestClient, db: Session) -> None:
    add_proxy(db, "10.0.0.1", status="ok")
    chosen = add_proxy(db, "10.0.0.2", name="Mỹ 2", status="error")

    response = client.post("/gmail", data=new(proxy_mode="pick", proxy_id=str(chosen.id)))

    assert account_profile(db).proxy_id == chosen.id  # type: ignore[union-attr]
    toast = toast_of(response)
    assert toast["tone"] == "info"
    assert "Proxy Mỹ 2 đang lỗi ở lần kiểm tra gần nhất" in toast["message"]


def test_pick_needs_a_proxy_from_the_pool(client: TestClient, db: Session) -> None:
    for proxy_id in ("", "9999", "abc"):
        response = client.post("/gmail", data=new(proxy_mode="pick", proxy_id=proxy_id))
        assert response.status_code == 422
        assert "Chọn một proxy trong kho." in response.text
    assert accounts(db) == []


def test_none_makes_a_profile_without_a_proxy(client: TestClient, db: Session) -> None:
    add_proxy(db, "10.0.0.1", status="ok")

    response = client.post("/gmail", data=new(proxy_mode="none"))

    profile = account_profile(db)
    assert profile is not None
    assert profile.proxy_id is None
    assert toast_of(response) == {
        "message": "Đã thêm tài khoản a@gmail.com · profile “a@gmail.com”.",
        "tone": "success",
    }


def test_switched_off_only_the_account_is_saved(client: TestClient, db: Session) -> None:
    add_proxy(db, "10.0.0.1", status="ok")
    response = client.post("/gmail", data=new(auto_profile=""))
    assert accounts(db) == ["a@gmail.com"]
    assert account_profile(db) is None
    assert toast_of(response)["message"] == "Đã thêm tài khoản a@gmail.com."


def test_an_unknown_choice_is_refused(client: TestClient, db: Session) -> None:
    response = client.post("/gmail", data=new(proxy_mode="lạ"))
    assert response.status_code == 422
    assert "Chọn một cách gắn proxy." in response.text
    assert accounts(db) == []


def test_a_wrong_account_keeps_the_choice_in_the_panel(client: TestClient, db: Session) -> None:
    chosen = add_proxy(db, "10.0.0.2", name="Mỹ 2", status="ok")
    response = client.post(
        "/gmail",
        data=new(
            email="khong-hop-le",
            proxy_mode="pick",
            proxy_id=str(chosen.id),
            proxy_label="Mỹ 2 · Hoạt động",  # the picker fills it so the panel can show it again
        ),
    )
    assert response.status_code == 422
    assert 'name="proxy_mode" value="pick" checked' in response.text
    assert f'name="proxy_id" value="{chosen.id}"' in response.text
    assert "Mỹ 2" in response.text


def test_a_switched_off_part_stays_off_in_the_panel(client: TestClient) -> None:
    response = client.post("/gmail", data=new(email="khong-hop-le", auto_profile=""))
    assert response.status_code == 422
    assert 'name="auto_profile" value="1" checked' not in response.text
    assert 'name="auto_profile" value="1"' in response.text


def test_a_failed_profile_keeps_the_account(app: FastAPI, client: TestClient, db: Session) -> None:
    def broken(_os: str) -> dict[str, Any]:
        raise RuntimeError("camoucat broke")

    app.state.fingerprint_generator = broken
    response = client.post("/gmail", data=new(proxy_mode="none"))

    assert response.status_code == 200
    assert accounts(db) == ["a@gmail.com"]
    assert account_profile(db) is None
    toast = toast_of(response)
    assert toast["tone"] == "info"
    assert "Chưa tạo được profile" in toast["message"]
    assert "Tạo profile" in toast["message"]
    page = client.get("/gmail").text
    cell = page.split('data-gmail-profile="a@gmail.com"')[1].split("</td>")[0]
    assert "Tạo profile" in cell


# ---------- paste a new proxy ----------


def stored_proxies(db: Session) -> list[Proxy]:
    db.expire_all()
    return list(db.scalars(select(Proxy).order_by(Proxy.id)))


def test_the_paste_choice_is_offered_to_proxies_managers(
    client: TestClient, client_with: Callable[..., TestClient]
) -> None:
    assert 'name="proxy_mode" value="paste"' in client.get("/gmail/new").text
    assert 'name="proxy_line"' in client.get("/gmail/new").text
    other = client_with("gmail.view", "gmail.manage", "profiles.manage")
    page = other.get("/gmail/new").text
    assert 'name="proxy_mode" value="paste"' not in page
    assert 'name="proxy_line"' not in page


def test_pasting_needs_proxies_manage(db: Session, client_with: Callable[..., TestClient]) -> None:
    other = client_with("gmail.view", "gmail.manage", "profiles.manage")
    response = other.post("/gmail", data=new(proxy_mode="paste", proxy_line="10.0.0.9:8080"))
    assert response.status_code == 403
    assert accounts(db) == []
    assert stored_proxies(db) == []


def test_paste_a_line_without_a_type(
    checking: FastAPI, client: TestClient, db: Session, http_proxy_port: int
) -> None:
    line = f"127.0.0.1:{http_proxy_port}"

    response = client.post("/gmail", data=new(proxy_mode="paste", proxy_line=line))

    assert response.status_code == 200
    [proxy] = stored_proxies(db)
    assert (proxy.scheme, proxy.host, proxy.port, proxy.status) == (
        "http",
        "127.0.0.1",
        http_proxy_port,
        "ok",
    )
    assert account_profile(db).proxy_id == proxy.id  # type: ignore[union-attr]
    toast = toast_of(response)
    assert toast["tone"] == "success"
    assert toast["message"].startswith(
        "Đã thêm tài khoản a@gmail.com · profile “a@gmail.com” · proxy"
    )
    assert line not in response.text  # never sent back

    again = client.post(
        "/gmail", data=new(email="b@gmail.com", proxy_mode="paste", proxy_line=line)
    )
    assert again.status_code == 200
    assert len(stored_proxies(db)) == 1
    assert account_profile(db, "b@gmail.com").proxy_id == proxy.id  # type: ignore[union-attr]


def test_a_pasted_proxy_that_fails_is_still_used(
    checking: FastAPI, client: TestClient, db: Session
) -> None:
    port = servers.closed_port()

    response = client.post(
        "/gmail", data=new(proxy_mode="paste", proxy_line=f"socks5://u:p@127.0.0.1:{port}")
    )

    assert response.status_code == 200
    [proxy] = stored_proxies(db)
    assert (proxy.scheme, proxy.username, proxy.status) == ("socks5", "u", "error")
    assert account_profile(db).proxy_id == proxy.id  # type: ignore[union-attr]
    toast = toast_of(response)
    assert toast["tone"] == "info"
    assert f"Proxy 127.0.0.1:{port} đang lỗi: " in toast["message"]


def test_a_pasted_line_already_stored_is_reused_without_a_check(
    client: TestClient, db: Session, checks: dict[str, CheckResult]
) -> None:
    stored = add_proxy(db, "10.0.0.7", port=3128, status="ok", username="u", password_encrypted="")
    checks["10.0.0.7"] = CheckResult(ok=False, error="không được gọi")

    response = client.post("/gmail", data=new(proxy_mode="paste", proxy_line="10.0.0.7:3128:u:p"))

    assert response.status_code == 200
    assert [p.id for p in stored_proxies(db)] == [stored.id]
    assert account_profile(db).proxy_id == stored.id  # type: ignore[union-attr]
    assert stored_proxies(db)[0].status == "ok"


def test_a_badly_written_line_saves_nothing(client: TestClient, db: Session) -> None:
    for line, message in (
        ("", "Dán một dòng proxy."),
        ("abc", "Sai định dạng."),
        ("ftp://1.2.3.4:21", "Loại proxy không hỗ trợ: ftp"),
    ):
        response = client.post("/gmail", data=new(proxy_mode="paste", proxy_line=line))
        assert response.status_code == 422, line
        assert message in response.text
    assert accounts(db) == []
    assert stored_proxies(db) == []


def test_a_line_whose_type_cannot_be_found_saves_nothing(
    checking: FastAPI, client: TestClient, db: Session
) -> None:
    response = client.post(
        "/gmail",
        data=new(proxy_mode="paste", proxy_line=f"127.0.0.1:{servers.closed_port()}"),
    )
    assert response.status_code == 422
    assert "Không nhận diện được loại proxy" in response.text
    assert accounts(db) == []
    assert stored_proxies(db) == []
