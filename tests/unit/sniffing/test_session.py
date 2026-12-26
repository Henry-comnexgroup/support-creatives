import asyncio
import base64
import json

from app.modules.sniffing.session import SniffSession
from tests.unit.sniffing.fakes import FakeContext, FakeRequest, FakeResponse, FakeWebSocket


def _session(tmp_path, **over):
    args = {
        "profile_id": 5,
        "profile_name": "shop-a",
        "started_by": "a@b.c",
        "max_body_bytes": 1000,
        "max_file_bytes": 10_000_000,
        "queue_max": 100,
        "settle_seconds": 0.3,
    }
    args.update(over)
    return SniffSession(tmp_path / "s.jsonl", **args)


def _lines(session):
    return [json.loads(x) for x in session.path.read_text(encoding="utf-8").splitlines()]


async def _settle(times=5):
    for _ in range(times):
        await asyncio.sleep(0.02)


def run(coro):
    return asyncio.run(coro)


def test_records_meta_entries_and_end(tmp_path):
    async def go():
        ctx, s = FakeContext(), _session(tmp_path)
        await s.start(ctx)
        req = FakeRequest(
            "https://x.com/api",
            "POST",
            headers={"Content-Type": "application/json"},
            post_data=b'{"u":1}',
        )
        ctx.simple(
            req, FakeResponse(req, 200, {"Content-Type": "application/json"}, b'{"ok":true}')
        )
        img = FakeRequest("https://x.com/a.png", resource_type="image")
        ctx.simple(img, FakeResponse(img, 200, {"Content-Type": "image/png"}, b"\x89PNG"))
        await _settle()
        assert s.stats.entries == 2 and s.stats.recording
        await s.stop("user")
        return ctx, s

    ctx, s = run(go())
    meta, a, b, end = _lines(s)
    assert meta["type"] == "meta" and meta["profile_id"] == 5 and meta["started_by"] == "a@b.c"
    assert a["id"] == 1 and a["method"] == "POST" and a["request"]["post_data"] == '{"u":1}'
    assert a["response"]["body"] == '{"ok":true}' and a["frame_url"] == "https://x.com/"
    assert b["response"]["body"] is None and b["response"]["body_encoding"] == "omitted"
    assert end == {**end, "type": "end", "reason": "user", "entries": 2, "dropped": 0}
    assert ctx.listener_count() == 0 and not s.stats.recording


def test_failed_request_and_unreadable_body(tmp_path):
    async def go():
        ctx, s = FakeContext(), _session(tmp_path)
        await s.start(ctx)
        ctx.simple(FakeRequest("http://localhost:1/", failure="NS_ERROR_CONNECTION_REFUSED"), None)
        gone = FakeRequest("https://x.com/j")
        ctx.simple(gone, FakeResponse(gone, 200, {"Content-Type": "application/json"}, None))
        await _settle()
        await s.stop()
        return s

    _, failed, gone, _ = _lines(run(go()))
    assert failed["response"] is None and failed["failure"] == "NS_ERROR_CONNECTION_REFUSED"
    assert gone["response"]["body_encoding"] == "unavailable"


def test_redirect_chain_links_entries(tmp_path):
    async def go():
        ctx, s = FakeContext(), _session(tmp_path)
        await s.start(ctx)
        first = FakeRequest("https://x.com/a")
        ctx.simple(first, FakeResponse(first, 302, {"Location": "/b"}, None))
        await _settle()
        second = FakeRequest("https://x.com/b", redirected_from=first)
        ctx.simple(second, FakeResponse(second, 200, {"Content-Type": "text/html"}, b"<p>hi</p>"))
        await _settle()
        await s.stop()
        return s

    _, one, two, _ = _lines(run(go()))
    assert one["response"]["status"] == 302 and one["response"]["body_encoding"] == "omitted"
    assert one["redirected_from"] is None and two["redirected_from"] == one["id"]


def test_redirect_that_starts_before_the_302_is_written_is_still_linked(tmp_path):
    async def go():
        ctx, s = FakeContext(), _session(tmp_path)
        await s.start(ctx)
        first = FakeRequest("https://x.com/a")
        first.response_obj = FakeResponse(first, 302, {"Location": "/b"}, None)
        second = FakeRequest("https://x.com/b", redirected_from=first)
        ctx.emit("request", first)
        ctx.emit("response", first.response_obj)
        ctx.emit("requestfinished", first)  # its entry is only built on a later loop turn
        ctx.emit("request", second)  # ...and the redirect is already here
        second.response_obj = FakeResponse(second, 200, {"Content-Type": "text/plain"}, b"ok")
        ctx.emit("response", second.response_obj)
        ctx.emit("requestfinished", second)
        await _settle()
        await s.stop()
        assert s._state.ids == {}
        return s

    _, one, two, _ = _lines(run(go()))
    assert two["redirected_from"] == one["id"]


def test_requests_before_start_and_after_stop_are_ignored(tmp_path):
    async def go():
        ctx, s = FakeContext(), _session(tmp_path)
        early = FakeRequest("https://x.com/early")
        await s.start(ctx)
        ctx.emit("requestfinished", early)  # began before the recording
        await _settle()
        await s.stop()
        late = FakeRequest("https://x.com/late")
        ctx.simple(late, FakeResponse(late))
        await _settle()
        return s

    lines = _lines(run(go()))
    assert [x["type"] for x in lines] == ["meta", "end"]


def test_in_flight_request_settles_then_is_marked_incomplete(tmp_path):
    async def go():
        ctx, s = FakeContext(), _session(tmp_path, settle_seconds=0.2)
        await s.start(ctx)
        done = FakeRequest("https://x.com/done")
        slow = FakeRequest("https://x.com/slow")
        ctx.emit("request", done)
        ctx.emit("request", slow)
        done.response_obj = FakeResponse(done)
        ctx.emit("response", done.response_obj)
        asyncio.get_running_loop().call_later(0.05, ctx.emit, "requestfinished", done)
        await s.stop("user")
        return s

    _, a, b, end = _lines(run(go()))
    assert a["url"].endswith("/done") and a["failure"] is None
    assert b["url"].endswith("/slow") and b["failure"] == "incomplete" and b["response"] is None
    assert end["entries"] == 2


def test_websocket_is_recorded_by_url_on_old_and_new_pages(tmp_path):
    async def go():
        ctx, s = FakeContext(), _session(tmp_path)
        old = ctx.new_page()  # open before the recording
        await s.start(ctx)
        new = ctx.new_page()  # opened during it
        sockets = [FakeWebSocket(), FakeWebSocket()]
        old.emit("websocket", sockets[0])
        new.emit("websocket", sockets[1])
        await _settle()
        await s.stop()
        assert old.listener_count() == 0 and new.listener_count() == 0
        assert ctx.listener_count() == 0
        assert [x.listener_count() for x in sockets] == [0, 0]
        return s

    lines = _lines(run(go()))
    sockets = [x for x in lines if x.get("resource_type") == "websocket"]
    assert len(sockets) == 2 and sockets[0]["url"] == "wss://x.com/live"


def test_websocket_frames_error_and_close_are_recorded(tmp_path):
    async def go():
        ctx, s = FakeContext(), _session(tmp_path, max_body_bytes=10)
        page = ctx.new_page()
        await s.start(ctx)
        sock = FakeWebSocket()
        page.emit("websocket", sock)
        sock.emit("framesent", "hi")
        sock.emit("framereceived", b"\x00\xff\x01\x02")
        sock.emit("framereceived", "y" * 25)
        sock.emit("socketerror", "reset")
        sock.emit("close", sock)
        await _settle()
        assert s.stats.entries == 1 and s.stats.ws_frames == 3
        await s.stop()
        assert sock.listener_count() == 0
        return s

    meta, opened, sent, got, big, error, closed, end = _lines(run(go()))
    assert meta["version"] == 2
    assert opened["type"] == "entry" and opened["resource_type"] == "websocket"
    assert [x["ws_id"] for x in (sent, got, big, error, closed)] == [opened["id"]] * 5
    assert sent["type"] == "ws_frame" and sent["direction"] == "sent"
    assert sent["payload"] == "hi" and sent["payload_encoding"] == "text"
    assert got["direction"] == "received" and got["payload_encoding"] == "base64"
    assert base64.b64decode(got["payload"]) == b"\x00\xff\x01\x02" and got["payload_size"] == 4
    assert big["payload"] == "y" * 10 and big["payload_truncated"] and big["payload_size"] == 25
    assert error["type"] == "ws_error" and error["error"] == "reset"
    assert closed["type"] == "ws_close"
    assert end["entries"] == 1 and end["ws_frames"] == 3 and end["dropped"] == 0


def test_frames_after_stop_is_pressed_are_not_recorded(tmp_path):
    async def go():
        ctx, s = FakeContext(), _session(tmp_path, settle_seconds=0.2)
        page = ctx.new_page()
        await s.start(ctx)
        sock = FakeWebSocket()
        page.emit("websocket", sock)
        sock.emit("framesent", "before")
        ctx.emit("request", FakeRequest("https://x.com/slow"))  # keeps the stop settling a while
        stopping = asyncio.ensure_future(s.stop())
        await asyncio.sleep(0.05)
        assert sock.listener_count() > 0  # still attached while the stop settles...
        sock.emit("framereceived", "during-stop")  # ...yet ignored
        await stopping
        assert sock.listener_count() == 0
        return s

    lines = _lines(run(go()))
    assert [x["payload"] for x in lines if x["type"] == "ws_frame"] == ["before"]
    assert lines[-1]["ws_frames"] == 1


def test_full_queue_drops_frames_and_counts_them(tmp_path):
    async def go():
        ctx, s = FakeContext(), _session(tmp_path, queue_max=1)
        page = ctx.new_page()
        await s.start(ctx)
        sock = FakeWebSocket()
        page.emit("websocket", sock)  # takes the only place in the queue
        for i in range(3):  # the writer cannot run between these synchronous emits
            sock.emit("framereceived", str(i))
        await s.stop()
        return s

    end = _lines(run(go()))[-1]
    assert end["dropped"] == 3 and end["entries"] == 1 and end["ws_frames"] == 0


def test_a_websocket_that_cannot_be_watched_is_still_recorded(tmp_path):
    class Odd(FakeWebSocket):
        def on(self, event, handler):
            raise RuntimeError("gone")

    async def go():
        ctx, s = FakeContext(), _session(tmp_path)
        page = ctx.new_page()
        await s.start(ctx)
        page.emit("websocket", Odd())
        await _settle()
        await s.stop()
        return s

    lines = _lines(run(go()))
    assert [x.get("resource_type") for x in lines[1:-1]] == ["websocket"]


def test_page_opened_while_stopping_is_not_watched(tmp_path):
    async def go():
        ctx, s = FakeContext(), _session(tmp_path)
        await s.start(ctx)
        s._closing = True
        page = ctx.new_page()
        assert page.listener_count() == 0

    run(go())


def test_full_queue_drops_and_counts(tmp_path):
    async def go():
        ctx, s = FakeContext(), _session(tmp_path, queue_max=1)
        await s.start(ctx)
        for i in range(5):  # the writer cannot run between these synchronous enqueues
            s._enqueue({"type": "entry", "id": i})
        await s.stop()
        return s

    s = run(go())
    lines = _lines(s)
    assert s.stats.dropped == 4 and lines[-1]["dropped"] == 4 and lines[-1]["entries"] == 1


def test_file_over_the_limit_stops_by_itself(tmp_path):
    finished = []

    async def go():
        ctx, s = FakeContext(), _session(tmp_path, max_file_bytes=300, on_finish=finished.append)
        await s.start(ctx)
        for i in range(10):
            req = FakeRequest(f"https://x.com/{i}")
            ctx.simple(req, FakeResponse(req, 200, {"Content-Type": "text/plain"}, b"x" * 200))
        await _settle(15)
        await s.stop("user")  # joins the stop already in progress
        return ctx, s

    ctx, s = run(go())
    assert _lines(s)[-1]["reason"] == "size" and finished == ["size"]
    assert ctx.listener_count() == 0


def test_stop_twice_is_harmless(tmp_path):
    async def go():
        ctx, s = FakeContext(), _session(tmp_path)
        await s.start(ctx)
        await asyncio.gather(s.stop("user"), s.stop("browser-closed"))
        await s.stop()
        return s

    lines = _lines(run(go()))
    assert [x["type"] for x in lines] == ["meta", "end"] and lines[-1]["reason"] == "user"


def test_stop_survives_a_closed_context(tmp_path):
    class Closed(FakeContext):
        def remove_listener(self, event, handler):
            raise RuntimeError("closed")

    async def go():
        s = _session(tmp_path)
        await s.start(Closed())
        await s.stop("browser-closed")
        return s

    assert _lines(run(go()))[-1]["reason"] == "browser-closed"


def test_a_failed_start_closes_the_file_and_detaches(tmp_path):
    class Refuses(FakeContext):
        def on(self, event, handler):
            if event == "requestfailed":
                raise RuntimeError("no")
            super().on(event, handler)

    async def go():
        ctx, s = Refuses(), _session(tmp_path)
        try:
            await s.start(ctx)
        except RuntimeError:
            pass
        else:
            raise AssertionError("start should fail")
        assert ctx.listener_count() == 0 and not s.stats.recording
        return s

    s = run(go())
    s.path.unlink()  # a file still open would make this fail on Windows
