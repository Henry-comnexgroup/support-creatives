"""D35: an extension adds its own box to the import panel and acts before the accounts are saved.

A fake extension stands in for profiles (whose box takes proxies), so these tests need nothing
outside gmail-accounts.
"""

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from jinja2 import FileSystemLoader
from sqlalchemy import func, select

from app.modules.gmail_accounts import service
from app.modules.gmail_accounts.models import GmailAccount
from app.modules.gmail_accounts.service import AccountExtension, ExtContext, ExtFormError

TEMPLATES = {
    "fake_box/_input.html": (
        '<textarea data-fake-box name="fake_box">{{ ext_values.get("fake_box", "") }}</textarea>'
        '{% if ext_errors.fake_box %}<p class="err">{{ ext_errors.fake_box }}</p>{% endif %}'
    ),
    "fake_box/_result.html": (
        '<p data-fake-result="{{ info.lines }}">accounts {{ info.seen | join(",") }}</p>'
    ),
}


class Prepared:
    def __init__(self, lines: int) -> None:
        self.lines = lines
        self.seen: list[int] = []


class FakeBox:
    """Takes the lines of its box before the accounts are saved, then sees the new accounts."""

    def __init__(self) -> None:
        self.accounts_at_prepare: list[int] = []
        self.after: list[tuple[list[int], Any]] = []

    async def prepare_import(self, ctx: ExtContext, values: Any) -> Prepared | None:
        with ctx.state.sessionmaker() as db:
            self.accounts_at_prepare.append(
                db.scalar(select(func.count()).select_from(GmailAccount)) or 0
            )
        text = str(values.get("fake_box", ""))
        if "xấu" in text:
            raise ExtFormError({"fake_box": "Ô giả có dòng xấu."})
        lines = [line for line in text.splitlines() if line.strip()]
        return Prepared(len(lines)) if lines else None

    def after_import(self, ctx: ExtContext, added_ids: list[int], _values: Any) -> list[str]:
        self.after.append((list(added_ids), ctx.prepared))
        if ctx.prepared is not None:
            ctx.prepared.seen = list(added_ids)
        return ["Giả: xong."]


@pytest.fixture
def fake_box(app: FastAPI, tmp_path: Path) -> Iterator[FakeBox]:
    folder = tmp_path / "fake_box_templates"
    for name, body in TEMPLATES.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(body, encoding="utf-8")
    app.state.templates.env.loader.loaders.append(FileSystemLoader(folder))
    found = FakeBox()
    unregister = service.register_extension(
        AccountExtension(
            view_permission="gmail.reveal",
            manage_permission="gmail.reveal",
            import_input_template="fake_box/_input.html",
            import_input_fields=("fake_box",),
            prepare_import=found.prepare_import,
            after_import=found.after_import,
            import_result_template="fake_box/_result.html",
        )
    )
    yield found
    unregister()


def accounts(app: FastAPI) -> dict[str, int]:
    with app.state.sessionmaker() as db:
        return {a.email: a.id for a in db.scalars(select(GmailAccount).order_by(GmailAccount.id))}


def test_the_panel_has_the_extension_box(client: TestClient, fake_box: FakeBox) -> None:
    assert "data-fake-box" in client.get("/gmail/import").text


def test_the_box_is_read_before_any_account_is_saved_and_reaches_after_import(
    app: FastAPI, client: TestClient, fake_box: FakeBox
) -> None:
    response = client.post(
        "/gmail/import", data={"text": "a@gmail.com|1\nb@gmail.com|2", "fake_box": "x\ny"}
    )

    assert response.status_code == 200
    assert fake_box.accounts_at_prepare == [0]
    ids = list(accounts(app).values())
    ((after_ids, prepared),) = fake_box.after
    assert after_ids == ids and isinstance(prepared, Prepared) and prepared.lines == 2
    assert f'data-fake-result="2">accounts {ids[0]},{ids[1]}</p>' in response.text
    assert "Giả: xong." in response.text


def test_a_wrong_box_is_refused_and_nothing_is_saved(
    app: FastAPI, client: TestClient, fake_box: FakeBox
) -> None:
    response = client.post("/gmail/import", data={"text": "a@gmail.com|1", "fake_box": "xấu"})

    assert response.status_code == 422
    assert "Ô giả có dòng xấu." in response.text
    assert 'name="fake_box">xấu</textarea>' in response.text  # what was sent is kept
    assert accounts(app) == {}
    assert fake_box.after == []


def test_only_the_box_is_enough(app: FastAPI, client: TestClient, fake_box: FakeBox) -> None:
    response = client.post("/gmail/import", data={"text": "  ", "fake_box": "x"})

    assert response.status_code == 200
    assert 'data-fake-result="1"' in response.text
    assert 'data-import-added="0"' in response.text
    assert accounts(app) == {} and fake_box.after == []


def test_both_boxes_empty_asks_for_a_line_of_either(client: TestClient, fake_box: FakeBox) -> None:
    response = client.post("/gmail/import", data={"text": " ", "fake_box": " "})

    assert response.status_code == 422
    assert "Dán ít nhất một dòng proxy hoặc Gmail." in response.text
    assert fake_box.accounts_at_prepare == []  # refused before any extension runs


def test_a_wrong_gmail_box_stops_before_the_extension(
    app: FastAPI, client: TestClient, fake_box: FakeBox
) -> None:
    too_many = "\n".join(f"u{i}@gmail.com|p" for i in range(5001))

    over = client.post("/gmail/import", data={"text": too_many, "fake_box": "x"})
    bad_status = client.post(
        "/gmail/import", data={"text": "a@gmail.com|1", "fake_box": "x", "status": "abc"}
    )

    assert over.status_code == 422 and "5.000" in over.text
    assert bad_status.status_code == 422 and "Trạng thái không hợp lệ" in bad_status.text
    assert fake_box.accounts_at_prepare == []
    assert accounts(app) == {}


def test_without_the_permission_there_is_no_box_and_it_is_never_read(
    client_with: Callable[..., TestClient], fake_box: FakeBox
) -> None:
    manager = client_with("gmail.view", "gmail.manage")

    assert "data-fake-box" not in manager.get("/gmail/import").text
    response = manager.post("/gmail/import", data={"text": "a@gmail.com|1", "fake_box": "xấu"})

    assert response.status_code == 200
    assert fake_box.accounts_at_prepare == []
    assert "data-fake-result" not in response.text


def test_without_any_extension_the_old_empty_message_stays(
    client_with: Callable[..., TestClient],
) -> None:
    # gmail.manage alone: no extension (profiles needs profiles.manage) takes a box of its own
    response = client_with("gmail.view", "gmail.manage").post("/gmail/import", data={"text": " "})

    assert response.status_code == 422
    assert "Dán ít nhất một dòng email|mật khẩu." in response.text
