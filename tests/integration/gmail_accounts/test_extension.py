"""D34: what another module adds to the Gmail pages, through `AccountExtension`.

A fake extension stands in for profiles, so these tests need nothing outside gmail-accounts.
Its templates live in a folder added to the app's loader by the fixture.
"""

import json
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from jinja2 import FileSystemLoader
from sqlalchemy.orm import Session

from app.modules.gmail_accounts import service
from app.modules.gmail_accounts.service import (
    AccountExtension,
    CreatedAccount,
    DeletePlan,
    ExtContext,
    ExtFormError,
    ExtNote,
    ImportPart,
    RowInfo,
)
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


# ---------- the add form ----------

FORM_TEMPLATE = (
    '<div data-fake-form>{{ ext_values.get("fake_field", "") }}'
    '{% if ext_errors.fake_field %}<p class="err">{{ ext_errors.fake_field }}</p>{% endif %}</div>'
)


class FakeForm:
    """An extension with a form part: refuses "xấu", notes what it did after the account."""

    def __init__(self) -> None:
        self.prepared: list[str] = []
        self.created: list[tuple[str, Any]] = []
        self.fail_after = False

    async def prepare(self, _ctx: ExtContext, data: Any) -> Any:
        value = str(data.get("fake_field", ""))
        self.prepared.append(value)
        if value == "xấu":
            raise ExtFormError({"fake_field": "Giá trị giả không hợp lệ."})
        return value.upper()

    async def after_create(self, _ctx: ExtContext, account: CreatedAccount, prepared: Any) -> Any:
        if self.fail_after:
            raise RuntimeError("broke")
        self.created.append((account.email, prepared))
        return [ExtNote(f"giả {prepared}"), ExtNote("Cảnh báo giả.", warning=True)]


@pytest.fixture
def fake_form(app: FastAPI, tmp_path: Path) -> Iterator[FakeForm]:
    folder = tmp_path / "fake_form"
    (folder / "fake_form").mkdir(parents=True)
    (folder / "fake_form" / "_form.html").write_text(FORM_TEMPLATE, encoding="utf-8")
    app.state.templates.env.loader.loaders.append(FileSystemLoader(folder))
    found = FakeForm()
    unregister = service.register_extension(
        AccountExtension(
            view_permission="gmail.reveal",
            manage_permission="gmail.reveal",
            form_template="fake_form/_form.html",
            prepare=found.prepare,
            after_create=found.after_create,
        )
    )
    yield found
    unregister()


def _toast(response: Any) -> dict[str, Any]:
    return json.loads(response.headers["HX-Trigger"])["sc:toast"]


def _new(**fields: str) -> dict[str, str]:
    return {"email": "a@gmail.com", "password": "mat-khau-1", "status": "new"} | fields


def test_the_add_panel_has_the_form_part(client: TestClient, fake_form: FakeForm) -> None:
    assert "data-fake-form" in client.get("/gmail/new").text


def test_the_edit_panel_has_no_form_part(
    app: FastAPI, client: TestClient, fake_form: FakeForm
) -> None:
    account_id = add_account(app, "a@gmail.com")
    assert "data-fake-form" not in client.get(f"/gmail/{account_id}/edit").text


def test_a_refused_form_part_saves_nothing(
    app: FastAPI, client: TestClient, fake_form: FakeForm
) -> None:
    response = client.post("/gmail", data=_new(fake_field="xấu"))
    assert response.status_code == 422
    assert "Giá trị giả không hợp lệ." in response.text
    assert ">xấu<" in response.text  # its own value comes back
    assert 'value="mat-khau-1"' not in response.text
    assert fake_form.created == []
    with app.state.sessionmaker() as db:
        assert service.list_accounts(db, service.GmailFilter()).total == 0


def test_both_errors_show_at_once(client: TestClient, fake_form: FakeForm) -> None:
    response = client.post("/gmail", data=_new(email="khong-hop-le", fake_field="xấu"))
    assert response.status_code == 422
    assert "Email không hợp lệ." in response.text
    assert "Giá trị giả không hợp lệ." in response.text


def test_notes_from_after_create_join_the_toast(client: TestClient, fake_form: FakeForm) -> None:
    response = client.post("/gmail", data=_new(fake_field="tốt"))
    assert response.status_code == 200
    assert fake_form.created == [("a@gmail.com", "TỐT")]
    assert _toast(response) == {
        "message": "Đã thêm tài khoản a@gmail.com · giả TỐT. Cảnh báo giả.",
        "tone": "info",
    }


def test_a_broken_after_create_keeps_the_account(
    app: FastAPI, client: TestClient, fake_form: FakeForm
) -> None:
    fake_form.fail_after = True
    response = client.post("/gmail", data=_new())
    assert response.status_code == 200
    toast = _toast(response)
    assert toast["tone"] == "info"
    assert toast["message"].startswith("Đã thêm tài khoản a@gmail.com.")
    assert "xem log" in toast["message"]
    with app.state.sessionmaker() as db:
        assert service.list_accounts(db, service.GmailFilter()).total == 1


def test_without_the_permission_the_form_part_is_skipped(
    client_with: Callable[..., TestClient], fake_form: FakeForm
) -> None:
    manager = client_with("gmail.view", "gmail.manage")
    assert "data-fake-form" not in manager.get("/gmail/new").text
    response = manager.post("/gmail", data=_new(fake_field="xấu"))
    assert response.status_code == 200
    assert _toast(response)["message"] == "Đã thêm tài khoản a@gmail.com."
    assert fake_form.prepared == []
    assert fake_form.created == []


# ---------- pasting a list ----------

IMPORT_TEMPLATE = (
    '<label data-fake-import><input type="checkbox" name="fake_import" value="1"'
    '{% if ext_values.get("fake_import") %} checked{% endif %}> Việc giả khi nhập</label>'
)


class FakeImport:
    def __init__(self) -> None:
        self.calls: list[tuple[list[int], str]] = []

    def after_import(self, _ctx: ExtContext, added_ids: list[int], values: Any) -> ImportPart:
        self.calls.append((list(added_ids), str(values.get("fake_import", ""))))
        return ImportPart([f"Giả: {len(added_ids)} tài khoản mới."])


@pytest.fixture
def fake_import(app: FastAPI, tmp_path: Path) -> Iterator[FakeImport]:
    folder = tmp_path / "fake_import"
    (folder / "fake_import").mkdir(parents=True)
    (folder / "fake_import" / "_option.html").write_text(IMPORT_TEMPLATE, encoding="utf-8")
    app.state.templates.env.loader.loaders.append(FileSystemLoader(folder))
    found = FakeImport()
    unregister = service.register_extension(
        AccountExtension(
            view_permission="gmail.reveal",
            manage_permission="gmail.reveal",
            import_template="fake_import/_option.html",
            after_import=found.after_import,
        )
    )
    yield found
    unregister()


def test_the_import_panel_has_the_option(client: TestClient, fake_import: FakeImport) -> None:
    assert "data-fake-import" in client.get("/gmail/import").text


def test_after_import_gets_the_new_accounts_in_order(
    app: FastAPI, client: TestClient, fake_import: FakeImport
) -> None:
    add_account(app, "cu@gmail.com")
    text = "b@gmail.com|mk1\ncu@gmail.com|mk2\na@gmail.com|mk3\nb@gmail.com|mk4\nhong"

    response = client.post("/gmail/import", data={"text": text, "fake_import": "1"})

    assert response.status_code == 200
    with app.state.sessionmaker() as db:
        ids = {a.email: a.id for a in service.list_accounts(db, service.GmailFilter()).items}
    assert fake_import.calls == [([ids["b@gmail.com"], ids["a@gmail.com"]], "1")]
    assert "Giả: 2 tài khoản mới." in response.text


def test_nothing_new_means_no_after_import(
    app: FastAPI, client: TestClient, fake_import: FakeImport
) -> None:
    add_account(app, "cu@gmail.com")
    client.post("/gmail/import", data={"text": "cu@gmail.com|mk"})
    assert fake_import.calls == []


def test_a_refused_paste_keeps_the_option_state(
    client: TestClient, fake_import: FakeImport
) -> None:
    response = client.post("/gmail/import", data={"text": "   ", "fake_import": "1"})
    assert response.status_code == 422
    assert 'name="fake_import" value="1" checked' in response.text


def test_without_the_permission_the_import_skips_the_extension(
    client_with: Callable[..., TestClient], fake_import: FakeImport
) -> None:
    manager = client_with("gmail.view", "gmail.manage")
    assert "data-fake-import" not in manager.get("/gmail/import").text
    response = manager.post("/gmail/import", data={"text": "a@gmail.com|mk", "fake_import": "1"})
    assert response.status_code == 200
    assert fake_import.calls == []


# ---------- deleting ----------


class FakeDelete:
    """Holds some accounts: frees "own" ones when asked, refuses "shared" ones."""

    def __init__(self, in_use: set[int]) -> None:
        self.in_use = in_use
        self.own: set[int] = set()
        self.shared: set[int] = set()
        self.ran: list[int] = []
        self.asked: list[int] = []

    def before_delete(self, _ctx: ExtContext, _db: Session, account: Any) -> DeletePlan:
        self.asked.append(account.id)
        if account.id in self.shared:
            return DeletePlan.refuse(f"{account.email} đang dùng chung.")
        if account.id in self.own:

            def run(_db: Session) -> None:
                self.ran.append(account.id)
                self.in_use.discard(account.id)

            return DeletePlan.also(f"máy giả của {account.email}", "máy giả", run)
        return DeletePlan.allow()

    def rows(self, _db: Session, ids: list[int]) -> dict[int, RowInfo]:
        return {
            i: RowInfo("của riêng", delete_confirm=f"Xóa {i} và máy giả?")
            for i in ids
            if i in self.own
        }


@pytest.fixture
def fake_delete(app: FastAPI, tmp_path: Path, in_use: set[int]) -> Iterator[FakeDelete]:
    folder = tmp_path / "fake_delete"
    (folder / "fake_delete").mkdir(parents=True)
    (folder / "fake_delete" / "_cell.html").write_text(
        "<td>{{ info.data if info }}</td>", encoding="utf-8"
    )
    app.state.templates.env.loader.loaders.append(FileSystemLoader(folder))
    found = FakeDelete(in_use)
    unregister = service.register_extension(
        AccountExtension(
            view_permission="gmail.reveal",
            manage_permission="gmail.reveal",
            header="Máy",
            cell_template="fake_delete/_cell.html",
            rows=found.rows,
            before_delete=found.before_delete,
            bulk_delete_note="Máy giả riêng cũng bị xóa.",
        )
    )
    yield found
    unregister()


def _exists(app: FastAPI, account_id: int) -> bool:
    with app.state.sessionmaker() as db:
        return service.get_account(db, account_id) is not None


def test_delete_also_runs_the_extension_first(
    app: FastAPI, client: TestClient, fake_delete: FakeDelete
) -> None:
    account_id = add_account(app, "a@gmail.com")
    fake_delete.in_use.add(account_id)
    fake_delete.own.add(account_id)

    response = client.post(f"/gmail/{account_id}/delete")

    assert response.status_code == 200
    assert fake_delete.ran == [account_id]
    assert not _exists(app, account_id)
    assert _toast(response)["message"] == "Đã xóa tài khoản a@gmail.com và máy giả của a@gmail.com."


def test_a_refusing_extension_keeps_the_account(
    app: FastAPI, client: TestClient, fake_delete: FakeDelete
) -> None:
    account_id = add_account(app, "a@gmail.com")
    fake_delete.in_use.add(account_id)
    fake_delete.shared.add(account_id)

    response = client.post(f"/gmail/{account_id}/delete")

    assert response.status_code == 409
    assert _toast(response)["message"] == "a@gmail.com đang dùng chung."
    assert _exists(app, account_id)
    assert fake_delete.ran == []


def test_allow_keeps_the_old_rules(
    app: FastAPI, client: TestClient, fake_delete: FakeDelete
) -> None:
    free = add_account(app, "a@gmail.com")
    held = add_account(app, "b@gmail.com")
    fake_delete.in_use.add(held)
    assert client.post(f"/gmail/{free}/delete").status_code == 200
    assert client.post(f"/gmail/{held}/delete").status_code == 409
    assert not _exists(app, free)
    assert _exists(app, held)


def test_bulk_delete_counts_each_kind(
    app: FastAPI, client: TestClient, fake_delete: FakeDelete
) -> None:
    free = add_account(app, "a@gmail.com")
    own = add_account(app, "b@gmail.com")
    shared = add_account(app, "c@gmail.com")
    fake_delete.in_use.update({own, shared})
    fake_delete.own.add(own)
    fake_delete.shared.add(shared)

    response = client.post("/gmail/bulk-delete", data={"ids": [free, own, shared]})

    assert _toast(response)["message"] == (
        "Đã xóa 2 tài khoản, kèm 1 máy giả. Giữ lại 1 tài khoản đang gán cho profile."
    )
    assert [_exists(app, i) for i in (free, own, shared)] == [False, False, True]


def test_the_row_and_bulk_confirmations_say_what_else_goes(
    app: FastAPI, client: TestClient, fake_delete: FakeDelete
) -> None:
    own = add_account(app, "b@gmail.com")
    add_account(app, "a@gmail.com")
    fake_delete.own.add(own)
    page = client.get("/gmail").text
    assert f'hx-confirm="Xóa {own} và máy giả?"' in page
    assert 'hx-confirm="Xóa tài khoản a@gmail.com?"' in page
    assert "Máy giả riêng cũng bị xóa." in page


def test_without_the_permission_deleting_skips_the_extension(
    app: FastAPI, client_with: Callable[..., TestClient], fake_delete: FakeDelete
) -> None:
    account_id = add_account(app, "a@gmail.com")
    fake_delete.in_use.add(account_id)
    fake_delete.own.add(account_id)
    manager = client_with("gmail.view", "gmail.manage")

    assert f'hx-confirm="Xóa {account_id} và máy giả?"' not in manager.get("/gmail").text
    assert manager.post(f"/gmail/{account_id}/delete").status_code == 409
    assert fake_delete.asked == []
    assert _exists(app, account_id)
