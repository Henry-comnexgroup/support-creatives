"""D34: what another module adds to the Gmail pages, through `AccountExtension`.

A fake extension stands in for profiles, so these tests need nothing outside gmail-accounts.
Its templates live in a folder added to the app's loader by the fixture.
"""

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from jinja2 import FileSystemLoader
from sqlalchemy.orm import Session

from app.modules.gmail_accounts import service
from app.modules.gmail_accounts.service import AccountExtension, RowInfo
from tests.integration.gmail_accounts.conftest import add_account

FAKE_TEMPLATES = {
    "fake_ext/_cell.html": (
        '<td data-fake-cell="{{ a.email }}">{{ info.data if info else "không" }}</td>'
    ),
    "fake_ext/_bulk.html": '<button type="button" id="fake-bulk">Việc giả</button>',
}


class FakeExtension:
    """Records what the Gmail pages ask of it."""

    def __init__(self) -> None:
        self.row_calls: list[list[int]] = []
        self.values: dict[int, str] = {}

    def rows(self, _db: Session, account_ids: list[int]) -> dict[int, RowInfo]:
        self.row_calls.append(sorted(account_ids))
        return {i: RowInfo(self.values[i]) for i in account_ids if i in self.values}

    def extension(self) -> AccountExtension:
        return AccountExtension(
            view_permission="gmail.reveal",  # any permission the admin has and a viewer lacks
            manage_permission="gmail.manage",
            header="Cột giả",
            cell_template="fake_ext/_cell.html",
            bulk_template="fake_ext/_bulk.html",
            rows=self.rows,
        )


@pytest.fixture
def fake(app: FastAPI, tmp_path: Path) -> Iterator[FakeExtension]:
    folder = tmp_path / "fake_templates"
    for name, body in FAKE_TEMPLATES.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(body, encoding="utf-8")
    app.state.templates.env.loader.loaders.append(FileSystemLoader(folder))
    found = FakeExtension()
    unregister = service.register_extension(found.extension())
    yield found
    unregister()


def test_the_column_shows_what_the_extension_returns(
    app: FastAPI, client: TestClient, fake: FakeExtension
) -> None:
    first = add_account(app, "a@gmail.com")
    add_account(app, "b@gmail.com")
    fake.values[first] = "Máy A"

    page = client.get("/gmail").text

    assert "Cột giả" in page
    assert '<td data-fake-cell="a@gmail.com">Máy A</td>' in page
    assert '<td data-fake-cell="b@gmail.com">không</td>' in page
    assert 'id="fake-bulk"' in page


def test_rows_are_asked_once_per_page(
    app: FastAPI, client: TestClient, fake: FakeExtension
) -> None:
    ids = [add_account(app, f"user{n}@gmail.com") for n in range(3)]
    client.get("/gmail")
    client.get("/gmail", headers={"HX-Target": "gmail-table"})
    assert fake.row_calls == [sorted(ids), sorted(ids)]


def test_without_the_permission_there_is_no_column(
    app: FastAPI, client_with: Callable[..., TestClient], fake: FakeExtension
) -> None:
    add_account(app, "a@gmail.com")
    viewer = client_with("gmail.view")
    page = viewer.get("/gmail").text
    assert "Cột giả" not in page
    assert "data-fake-cell" not in page
    assert 'id="fake-bulk"' not in page
    assert fake.row_calls == []


def test_the_bulk_button_needs_the_manage_permission(
    app: FastAPI, client_with: Callable[..., TestClient], fake: FakeExtension
) -> None:
    add_account(app, "a@gmail.com")
    page = client_with("gmail.view", "gmail.reveal").get("/gmail").text
    assert "data-fake-cell" in page
    assert 'id="fake-bulk"' not in page


def test_the_empty_row_spans_the_extra_column(client: TestClient, fake: FakeExtension) -> None:
    page = client.get("/gmail?q=khong-co-ai").text
    columns = page.count('<th scope="col"')
    assert f'colspan="{columns}"' in page


def test_an_extension_with_no_rows_function_shows_empty_cells(
    app: FastAPI, client: TestClient, tmp_path: Path
) -> None:
    folder = tmp_path / "bare"
    (folder / "bare").mkdir(parents=True)
    (folder / "bare" / "_cell.html").write_text("<td data-bare>{{ info }}</td>", encoding="utf-8")
    app.state.templates.env.loader.loaders.append(FileSystemLoader(folder))
    unregister = service.register_extension(
        AccountExtension(
            view_permission="gmail.view",
            manage_permission="gmail.manage",
            header="Trống",
            cell_template="bare/_cell.html",
        )
    )
    try:
        add_account(app, "a@gmail.com")
        assert "<td data-bare>None</td>" in client.get("/gmail").text
    finally:
        unregister()


def _registered() -> list[Any]:
    return service.extensions()


def test_unregister_removes_only_that_extension(fake: FakeExtension) -> None:
    before = _registered()
    extra = AccountExtension(view_permission="x", manage_permission="y", header="Thêm")
    unregister = service.register_extension(extra)
    assert _registered() == [*before, extra]
    unregister()
    unregister()  # twice is harmless (shutdown hooks may run twice in tests)
    assert _registered() == before


# ---------- the filter ----------


@pytest.fixture
def held(app: FastAPI) -> Iterator[set[int]]:
    """An extension that says which accounts it holds, filtered as "Giữ: Có / Chưa có"."""
    holding: set[int] = set()
    unregister = service.register_extension(
        AccountExtension(
            view_permission="gmail.reveal",
            manage_permission="gmail.manage",
            filter_param="held",
            filter_label="Giữ",
            held_ids=lambda _db: frozenset(holding),
        )
    )
    yield holding
    unregister()


def _emails(page: str) -> list[str]:
    return [part.split('"')[0] for part in page.split('data-gmail-row="')[1:]]


def test_filter_by_what_the_extension_holds(
    app: FastAPI, client: TestClient, held: set[int]
) -> None:
    a = add_account(app, "a@gmail.com")
    add_account(app, "b@gmail.com")
    c = add_account(app, "c@gmail.com", notes="ghi chú")
    held.update({a, c})

    page = client.get("/gmail").text
    assert '<select name="held"' in page
    assert sorted(_emails(page)) == ["a@gmail.com", "b@gmail.com", "c@gmail.com"]
    assert sorted(_emails(client.get("/gmail?held=has").text)) == ["a@gmail.com", "c@gmail.com"]
    assert _emails(client.get("/gmail?held=none").text) == ["b@gmail.com"]
    assert _emails(client.get("/gmail?held=has&q=ghi").text) == ["c@gmail.com"]
    assert sorted(_emails(client.get("/gmail?held=nonsense").text)) == [
        "a@gmail.com",
        "b@gmail.com",
        "c@gmail.com",
    ]


def test_the_filter_is_kept_by_the_pager(app: FastAPI, client: TestClient, held: set[int]) -> None:
    for n in range(60):
        add_account(app, f"user{n:02d}@gmail.com")
    page = client.get("/gmail?held=none").text
    pager = page.split('<nav class="pager"')[1].split("</nav>")[0]
    assert "held=none" in pager


def test_without_the_permission_the_filter_is_ignored(
    app: FastAPI, client_with: Callable[..., TestClient], held: set[int]
) -> None:
    held.add(add_account(app, "a@gmail.com"))
    add_account(app, "b@gmail.com")
    viewer = client_with("gmail.view")
    page = viewer.get("/gmail?held=has").text
    assert '<select name="held"' not in page
    assert sorted(_emails(page)) == ["a@gmail.com", "b@gmail.com"]
