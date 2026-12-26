"""D38: the Cookie column of /gmail copies the whole cookie as pasted, in a real browser."""

from collections.abc import Callable

import pytest
from fastapi import FastAPI
from playwright.sync_api import Page, expect

from app.modules.gmail_accounts import service
from app.modules.gmail_accounts.service import GmailForm
from app.modules.identity.models import Permission, Role

pytestmark = pytest.mark.browser
COOKIE = "c_user=100012345678; xs=12%3AbcDEF%3A2%3A1766700000; datr=Zz9-AbCdEfGh"


def add(app: FastAPI, email: str, cookie: str) -> None:
    with app.state.sessionmaker() as db:
        service.create_account(
            db, app.state.cipher, GmailForm(email=email, password="p", cookie=cookie)
        )


def test_the_copy_button_copies_the_whole_cookie(
    live_app: FastAPI, live_server: str, page_as: Callable[..., Page]
) -> None:
    add(live_app, "d38.copy@example.org", COOKIE)
    page = page_as("admin")
    page.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=live_server)

    page.goto("/gmail?q=d38.copy")
    row = page.locator('tr[data-gmail-row="d38.copy@example.org"]')
    expect(row.locator(".cookie-preview")).to_have_text("c_user=100012345…")
    row.get_by_role("button", name="Sao chép cookie của d38.copy@example.org").click()

    expect(page.locator("#toasts")).to_contain_text("Đã sao chép.")
    assert page.evaluate("() => navigator.clipboard.readText()") == COOKIE


def test_without_reveal_there_is_nothing_to_copy(
    live_app: FastAPI, page_as: Callable[..., Page]
) -> None:
    add(live_app, "d38.view@example.org", COOKIE)
    with live_app.state.sessionmaker() as db:
        db.add(
            Role(key="d38_view", name="d38_view", permissions=[db.get(Permission, "gmail.view")])
        )
        db.commit()
    viewer = page_as("d38_view")

    viewer.goto("/gmail?q=d38.view")
    row = viewer.locator('tr[data-gmail-row="d38.view@example.org"]')

    expect(row.locator(".chip")).to_have_text("Có")
    expect(
        row.get_by_role("button", name="Sao chép cookie của d38.view@example.org")
    ).to_have_count(0)
    assert "c_user" not in viewer.content()
