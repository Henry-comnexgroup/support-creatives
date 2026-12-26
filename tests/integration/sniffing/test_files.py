"""The "Các lần sniff" panel: list, download, delete, delete all, clean-up with the profile."""

import json

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.modules.sniffing import store
from tests.integration.browser_runtime.test_routes import profile
from tests.integration.sniffing.conftest import wait_until
from tests.integration.sniffing.test_routes import HX, open_running, toast
from tests.integration.sniffing.test_service import fetch
from tests.support.browser import FakeLauncher


def write(
    app: FastAPI,
    profile_id: int,
    name: str,
    *,
    end: str | None = "user",
    entries: int = 2,
    ws_frames: int | None = None,
):
    """A sniff file; `ws_frames` makes it a version 2 file whose `end` counts that many frames."""
    folder = store.profile_dir(app.state.settings.data_dir, profile_id)
    folder.mkdir(parents=True, exist_ok=True)
    meta = {"type": "meta", "started_at": "2026-12-25T10:00:00.000Z", "started_by": "dev@x.local"}
    if ws_frames is not None:
        meta["version"] = 2
    lines: list[dict] = [meta]
    lines += [{"type": "entry", "id": i, "url": f"https://x.com/{i}"} for i in range(entries)]
    if end:
        lines.append(
            {
                "type": "end",
                "stopped_at": "2026-12-25T10:01:05.000Z",
                "reason": end,
                "entries": entries,
                "dropped": 0,
                **({} if ws_frames is None else {"ws_frames": ws_frames}),
            }
        )
    path = folder / name
    path.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")
    return path


def exists(app: FastAPI, profile_id: int, name: str) -> bool:
    return store.resolve(app.state.settings.data_dir, profile_id, name) is not None


def test_empty_panel_explains_how_to_start(client: TestClient, ready: FastAPI) -> None:
    pid = profile(ready)
    html = client.get(f"/sniff/{pid}/files", headers=HX).text
    assert "Chưa có file nào" in html and "Xóa tất cả" not in html


def test_panel_lists_files_newest_first_with_what_happened(
    client: TestClient, ready: FastAPI
) -> None:
    pid = profile(ready, "shop-a")
    write(ready, pid, "20261225-100000.jsonl", end="user")
    write(ready, pid, "20261225-110000.jsonl", end="browser-closed", entries=5)
    write(ready, pid, "20261225-120000.jsonl", end=None, entries=1)
    html = client.get(f"/sniff/{pid}/files", headers=HX).text
    assert (
        html.index("20261225-120000")
        < html.index("20261225-110000")
        < html.index("20261225-100000")
    )
    assert "Dừng tay" in html and "Trình duyệt đóng" in html and "Chưa chốt" in html
    assert "1 phút 5 giây" in html and "dev@x.local" in html and "shop-a" in html
    assert f"/sniff/{pid}/files/20261225-100000.jsonl/delete" in html and "Xóa tất cả" in html
    assert f'href="/sniff/{pid}/files/20261225-100000.jsonl"' in html


def test_panel_counts_websocket_frames_and_shows_a_dash_for_old_files(
    client: TestClient, ready: FastAPI
) -> None:
    pid = profile(ready)
    write(ready, pid, "20261225-100000.jsonl", entries=3)  # version 1: frames were not recorded
    write(ready, pid, "20261225-110000.jsonl", entries=57, ws_frames=340)
    html = client.get(f"/sniff/{pid}/files", headers=HX).text

    def row(name: str) -> str:
        return html.split(f'data-sniff-file="{name}"', 1)[1].split("</tr>", 1)[0]

    assert "<th>Frame WS</th>" in html
    assert "<td>340</td>" in row("20261225-110000.jsonl")
    assert "<td>—</td>" in row("20261225-100000.jsonl")
    assert client.get(f"/sniff/{pid}/files/20261225-100000.jsonl").status_code == 200


def test_download_gives_the_file_as_an_attachment_without_caching(
    client: TestClient, ready: FastAPI
) -> None:
    pid = profile(ready)
    path = write(ready, pid, "20261225-100000.jsonl")
    response = client.get(f"/sniff/{pid}/files/20261225-100000.jsonl")
    assert response.status_code == 200 and response.content == path.read_bytes()
    assert response.headers["cache-control"] == "no-store"
    assert "attachment" in response.headers["content-disposition"]
    assert response.headers["content-type"].startswith("application/x-ndjson")


def test_bad_names_and_other_profiles_files_are_404(client: TestClient, ready: FastAPI) -> None:
    one, two = profile(ready, "a"), profile(ready, "b")
    write(ready, one, "20261225-100000.jsonl")
    for path in (
        f"/sniff/{two}/files/20261225-100000.jsonl",  # belongs to the other profile
        f"/sniff/{one}/files/notes.txt",
        f"/sniff/{one}/files/20261225-100001.jsonl",  # does not exist
        f"/sniff/{one}/files/..%5C20261225-100000.jsonl",
    ):
        assert client.get(path).status_code == 404, path
    assert (
        client.post(f"/sniff/{two}/files/20261225-100000.jsonl/delete", headers=HX).status_code
        == 404
    )
    assert exists(ready, one, "20261225-100000.jsonl")


def test_delete_one_and_delete_all(client: TestClient, ready: FastAPI) -> None:
    pid = profile(ready)
    write(ready, pid, "20261225-100000.jsonl")
    write(ready, pid, "20261225-110000.jsonl")
    write(ready, pid, "20261225-120000.jsonl")
    response = client.post(f"/sniff/{pid}/files/20261225-100000.jsonl/delete", headers=HX)
    assert response.status_code == 200 and toast(response)["tone"] == "success"
    assert "20261225-100000" not in response.text and "20261225-110000" in response.text
    response = client.post(f"/sniff/{pid}/files/delete-all", headers=HX)
    assert "Đã xóa 2 file" in toast(response)["message"] and "Chưa có file nào" in response.text
    assert store.list_files(ready.state.settings.data_dir, pid) == []
    assert (
        client.post(f"/sniff/{pid}/files/20261225-100000.jsonl/delete", headers=HX).status_code
        == 404
    )


def test_the_file_being_recorded_is_kept_and_cannot_be_downloaded(
    client: TestClient, ready: FastAPI, launcher: FakeLauncher
) -> None:
    pid = open_running(client, ready)
    write(ready, pid, "20200101-000000.jsonl")
    client.post(f"/sniff/{pid}/start", headers=HX)
    fetch(ready, launcher, "https://x.com/a")
    name = ready.state.sniff_manager.info(pid).name
    html = client.get(f"/sniff/{pid}/files", headers=HX).text
    assert "Đang ghi" in html and f"/sniff/{pid}/files/{name}/delete" not in html

    assert client.get(f"/sniff/{pid}/files/{name}").status_code == 404
    refused = client.post(f"/sniff/{pid}/files/{name}/delete", headers=HX)
    assert toast(refused)["tone"] == "error" and exists(ready, pid, name)
    kept = client.post(f"/sniff/{pid}/files/delete-all", headers=HX)
    assert "Đã xóa 1 file" in toast(kept)["message"] and "được giữ lại" in toast(kept)["message"]
    assert exists(ready, pid, name) and not exists(ready, pid, "20200101-000000.jsonl")

    client.post(f"/sniff/{pid}/stop", headers=HX)
    wait_until(lambda: client.get(f"/sniff/{pid}/files/{name}").status_code == 200)


def test_without_sniffing_download_there_is_no_panel_button_and_routes_are_403(
    ready: FastAPI, client_with
) -> None:
    pid = profile(ready)
    write(ready, pid, "20261225-100000.jsonl")
    member = client_with("profiles.view", "sniffing.run")
    for method, path in (
        ("get", f"/sniff/{pid}/files"),
        ("get", f"/sniff/{pid}/files/20261225-100000.jsonl"),
        ("post", f"/sniff/{pid}/files/20261225-100000.jsonl/delete"),
        ("post", f"/sniff/{pid}/files/delete-all"),
    ):
        assert getattr(member, method)(path, headers=HX).status_code == 403
    assert f"/sniff/{pid}/files" not in member.get("/profiles").text
    allowed = client_with("profiles.view", "sniffing.download")
    assert f'hx-get="/sniff/{pid}/files"' in allowed.get("/profiles").text


def test_deleting_the_profile_deletes_its_sniff_folder(client: TestClient, ready: FastAPI) -> None:
    pid, other = profile(ready, "a"), profile(ready, "b")
    write(ready, pid, "20261225-100000.jsonl")
    write(ready, other, "20261225-100000.jsonl")
    client.post(f"/profiles/{pid}/delete", headers=HX)
    root = ready.state.settings.data_dir
    assert not store.profile_dir(root, pid).exists()
    assert store.profile_dir(root, other).exists()


def test_a_failing_clean_up_does_not_undo_the_delete(
    client: TestClient, ready: FastAPI, monkeypatch
) -> None:
    from app.modules.profiles import service as profiles

    def broken(profile_id, settings):
        raise OSError("disk says no")

    monkeypatch.setattr(profiles, "_after_delete", [broken, *profiles._after_delete])
    pid = profile(ready)
    write(ready, pid, "20261225-100000.jsonl")
    assert client.post(f"/profiles/{pid}/delete", headers=HX).status_code == 200
    with ready.state.sessionmaker() as db:
        assert profiles.get_profile(db, pid) is None
    assert not store.profile_dir(ready.state.settings.data_dir, pid).exists()  # the next one ran
