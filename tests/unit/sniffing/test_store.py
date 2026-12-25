import asyncio
import json
from datetime import datetime

import pytest

from app.modules.sniffing import store
from app.modules.sniffing.session import SniffSession
from tests.unit.sniffing.fakes import FakeContext, FakeRequest, FakeResponse, FakeWebSocket

NOW = datetime(2026, 12, 25, 10, 0, 0)


def _write(root, profile_id, name, *, end=True, entries=2):
    folder = store.profile_dir(root, profile_id)
    folder.mkdir(parents=True, exist_ok=True)
    lines = [{"type": "meta", "started_at": "2026-12-25T10:00:00.000Z", "started_by": "a@b.c"}]
    lines += [{"type": "entry", "id": i} for i in range(1, entries + 1)]
    if end:
        lines.append(
            {
                "type": "end",
                "stopped_at": "2026-12-25T10:01:00.000Z",
                "reason": "user",
                "entries": entries,
                "dropped": 1,
            }
        )
    path = folder / name
    path.write_text("\n".join(json.dumps(x) for x in lines) + "\n", encoding="utf-8")
    return path


def test_new_path_creates_folder_and_avoids_taken_names(tmp_path):
    first = store.new_path(tmp_path, 7, NOW)
    assert first == tmp_path / "sniffs" / "7" / "20261225-100000.jsonl"
    first.write_text("x")
    second = store.new_path(tmp_path, 7, NOW)
    assert second.name == "20261225-100001.jsonl"


@pytest.mark.parametrize(
    "name",
    [
        "../x.jsonl",
        "a.jsonl",
        "20261225-100000.json",
        "20261225-100000.jsonl/",
        "..\\20261225-100000.jsonl",
        "",
        "20261225-100000.jsonl\n",
    ],
)
def test_resolve_rejects_bad_names(tmp_path, name):
    _write(tmp_path, 1, "20261225-100000.jsonl")
    assert store.resolve(tmp_path, 1, name) is None


def test_resolve_finds_file_only_in_own_profile(tmp_path):
    path = _write(tmp_path, 1, "20261225-100000.jsonl")
    assert store.resolve(tmp_path, 1, path.name) == path.resolve()
    assert store.resolve(tmp_path, 2, path.name) is None
    assert store.resolve(tmp_path, 1, "20261225-100001.jsonl") is None


def test_resolve_refuses_a_link_out_of_the_folder(tmp_path):
    outside = tmp_path / "secret.txt"
    outside.write_text("s")
    folder = store.profile_dir(tmp_path, 1)
    folder.mkdir(parents=True)
    link = folder / "20261225-100000.jsonl"
    try:
        link.symlink_to(outside)
    except OSError:
        pytest.skip("this system does not allow creating links")
    assert store.resolve(tmp_path, 1, link.name) is None


def test_list_files_newest_first_with_meta_and_end(tmp_path):
    _write(tmp_path, 1, "20261225-100000.jsonl", entries=2)
    _write(tmp_path, 1, "20261225-110000.jsonl", entries=5)
    (store.profile_dir(tmp_path, 1) / "notes.txt").write_text("ignore me")
    files = store.list_files(tmp_path, 1)
    assert [f.name for f in files] == ["20261225-110000.jsonl", "20261225-100000.jsonl"]
    f = files[1]
    assert (f.started_by, f.reason, f.entries, f.dropped) == ("a@b.c", "user", 2, 1)
    assert f.stopped_at == "2026-12-25T10:01:00.000Z" and f.size > 0


def test_unfinished_file_counts_lines(tmp_path):
    _write(tmp_path, 1, "20261225-100000.jsonl", end=False, entries=3)
    f = store.list_files(tmp_path, 1)[0]
    assert f.reason is None and f.stopped_at is None and f.entries == 3


def test_damaged_or_empty_file_is_listed_without_crashing(tmp_path):
    folder = store.profile_dir(tmp_path, 1)
    folder.mkdir(parents=True)
    (folder / "20261225-100000.jsonl").write_text("")
    (folder / "20261225-110000.jsonl").write_text("not json\n{broken")
    files = store.list_files(tmp_path, 1)
    assert len(files) == 2 and all(f.started_at is None and f.reason is None for f in files)


def test_list_without_folder_is_empty(tmp_path):
    assert store.list_files(tmp_path, 9) == []


def test_delete_one_all_and_folder(tmp_path):
    _write(tmp_path, 1, "20261225-100000.jsonl")
    _write(tmp_path, 1, "20261225-110000.jsonl")
    _write(tmp_path, 2, "20261225-100000.jsonl")
    assert store.delete_file(tmp_path, 1, "20261225-100000.jsonl") is True
    assert store.delete_file(tmp_path, 1, "20261225-100000.jsonl") is False
    assert store.delete_file(tmp_path, 1, "../2/20261225-100000.jsonl") is False
    assert store.delete_all(tmp_path, 1) == 1
    assert store.list_files(tmp_path, 2) != []
    assert store.remove_profile_dir(tmp_path, 2) is True
    assert store.remove_profile_dir(tmp_path, 2) is False
    assert not store.profile_dir(tmp_path, 2).exists()


# ----- files with WebSocket frames (D25) -----


def _recorded(root, name="20261225-130000.jsonl"):
    """A version 2 file written by SniffSession itself: one request, and one WebSocket with two
    frames, an error and a close."""
    path = store.profile_dir(root, 1) / name
    path.parent.mkdir(parents=True, exist_ok=True)

    async def go():
        ctx = FakeContext()
        page = ctx.new_page()
        session = SniffSession(
            path,
            profile_id=1,
            profile_name="p",
            started_by="a@b.c",
            max_body_bytes=100,
            max_file_bytes=10_000_000,
            queue_max=100,
        )
        await session.start(ctx)
        req = FakeRequest("https://x.com/a")
        ctx.simple(req, FakeResponse(req, 200, {"Content-Type": "text/plain"}, b"ok"))
        sock = FakeWebSocket()
        page.emit("websocket", sock)
        sock.emit("framesent", "hi")
        sock.emit("framereceived", b"\x00")
        sock.emit("socketerror", "reset")
        sock.emit("close", sock)
        for _ in range(5):
            await asyncio.sleep(0.02)
        await session.stop("user")

    asyncio.run(go())
    return path


def test_describe_a_version_2_file(tmp_path):
    f = store.describe(_recorded(tmp_path))
    assert (f.reason, f.entries, f.ws_frames, f.dropped) == ("user", 2, 2, 0)


def test_unfinished_version_2_file_counts_lines_by_type(tmp_path):
    path = _recorded(tmp_path)
    lines = path.read_text(encoding="utf-8").splitlines()
    assert json.loads(lines[-1])["type"] == "end"
    path.write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")  # as if the app died
    f = store.describe(path)
    assert f.reason is None and f.entries == 2 and f.ws_frames == 2


def test_version_1_files_have_no_frame_count(tmp_path):
    ended = store.describe(_write(tmp_path, 1, "20261225-100000.jsonl", entries=3))
    unfinished = store.describe(_write(tmp_path, 1, "20261225-110000.jsonl", end=False, entries=4))
    assert (ended.entries, ended.ws_frames) == (3, None)
    assert (unfinished.entries, unfinished.ws_frames) == (4, None)
