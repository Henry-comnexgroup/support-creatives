"""D35: an extension's `after_import` returns an ImportPart; its `info` fills the extension's part
of the result panel (Sửa đổi 1: the import panel has no box of an extension's own any more).

A fake extension stands in for profiles (whose part lists which proxy each new account got), so
these tests need nothing outside gmail-accounts.
"""

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from jinja2 import FileSystemLoader
from sqlalchemy import select

from app.modules.gmail_accounts import service
from app.modules.gmail_accounts.models import GmailAccount
from app.modules.gmail_accounts.service import AccountExtension, ExtContext, ImportPart

TEMPLATES = {
    "fake_part/_result.html": '<p data-fake-result>accounts {{ info | join(",") }}</p>',
}


class FakePart:
    """Sees the new accounts; shows them in its part unless told to show none."""

    def __init__(self) -> None:
        self.after: list[list[int]] = []
        self.show = True

    def after_import(self, _ctx: ExtContext, added_ids: list[int], _values: Any) -> ImportPart:
        self.after.append(list(added_ids))
        return ImportPart(["Giả: xong."], list(added_ids) if self.show else None)


@pytest.fixture
def fake_part(app: FastAPI, tmp_path: Path) -> Iterator[FakePart]:
    folder = tmp_path / "fake_part_templates"
    for name, body in TEMPLATES.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(body, encoding="utf-8")
    app.state.templates.env.loader.loaders.append(FileSystemLoader(folder))
    found = FakePart()
    unregister = service.register_extension(
        AccountExtension(
            view_permission="gmail.reveal",
            manage_permission="gmail.reveal",
            after_import=found.after_import,
            import_result_template="fake_part/_result.html",
        )
    )
    yield found
    unregister()


def accounts(app: FastAPI) -> dict[str, int]:
    with app.state.sessionmaker() as db:
        return {a.email: a.id for a in db.scalars(select(GmailAccount).order_by(GmailAccount.id))}


def test_the_info_of_after_import_fills_the_extension_part(
    app: FastAPI, client: TestClient, fake_part: FakePart
) -> None:
    response = client.post("/gmail/import", data={"text": "a@gmail.com|1\nb@gmail.com|2"})

    assert response.status_code == 200
    ids = list(accounts(app).values())
    assert fake_part.after == [ids]
    assert f"<p data-fake-result>accounts {ids[0]},{ids[1]}</p>" in response.text
    assert "Giả: xong." in response.text


def test_no_info_means_no_part_but_the_notes_still_show(
    client: TestClient, fake_part: FakePart
) -> None:
    fake_part.show = False

    response = client.post("/gmail/import", data={"text": "a@gmail.com|1"})

    assert response.status_code == 200
    assert "data-fake-result" not in response.text
    assert "Giả: xong." in response.text


def test_nothing_new_means_no_part(app: FastAPI, client: TestClient, fake_part: FakePart) -> None:
    client.post("/gmail/import", data={"text": "a@gmail.com|1"})
    fake_part.after.clear()

    response = client.post("/gmail/import", data={"text": "a@gmail.com|1"})  # a duplicate

    assert response.status_code == 200
    assert fake_part.after == []
    assert "data-fake-result" not in response.text


def test_an_empty_paste_asks_for_a_gmail_line_even_with_an_extension(
    client: TestClient, fake_part: FakePart
) -> None:
    response = client.post("/gmail/import", data={"text": " "})

    assert response.status_code == 422
    assert "Dán ít nhất một dòng email|mật khẩu." in response.text
    assert "dòng proxy hoặc Gmail" not in response.text  # D35's two-box message is gone
    assert fake_part.after == []


def test_a_wrong_gmail_box_stops_before_the_extension(
    app: FastAPI, client: TestClient, fake_part: FakePart
) -> None:
    too_many = "\n".join(f"u{i}@gmail.com|p" for i in range(5001))

    over = client.post("/gmail/import", data={"text": too_many})
    bad_status = client.post("/gmail/import", data={"text": "a@gmail.com|1", "status": "abc"})

    assert over.status_code == 422 and "5.000" in over.text
    assert bad_status.status_code == 422 and "Trạng thái không hợp lệ" in bad_status.text
    assert fake_part.after == []
    assert accounts(app) == {}


def test_without_the_permission_after_import_never_runs(
    client_with: Callable[..., TestClient], fake_part: FakePart
) -> None:
    manager = client_with("gmail.view", "gmail.manage")

    response = manager.post("/gmail/import", data={"text": "a@gmail.com|1"})

    assert response.status_code == 200
    assert fake_part.after == []
    assert "data-fake-result" not in response.text


def test_without_any_extension_the_old_empty_message_stays(
    client_with: Callable[..., TestClient],
) -> None:
    # gmail.manage alone: no extension (profiles needs profiles.manage) acts on the paste
    response = client_with("gmail.view", "gmail.manage").post("/gmail/import", data={"text": " "})

    assert response.status_code == 422
    assert "Dán ít nhất một dòng email|mật khẩu." in response.text
