"""API HTTP: server thật trên một cổng trống, engine giả, gọi bằng httpx2."""

import threading

import httpx2
import pytest
from fakes import COOKIES, PNG, PROXY, FakeBridges, FakeEngine

from tool_muse.runner import Runner
from tool_muse.server import make_server

TOKEN = "k" * 32
AUTH = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture
def api(tmp_path):
    runner = Runner(
        FakeEngine(),
        home=str(tmp_path / "home"),
        spawn=lambda f, *a: f(*a),
        proxy_check=lambda p: {"alive": True, "ip": "203.0.113.10", "country": "US", "ms": 90},
        bridges=FakeBridges(),
    )
    server = make_server(runner, TOKEN, "127.0.0.1", 0, {"version": "test", "museOk": True, "browser": "chrome", "parallel": 1})
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    with httpx2.Client(base_url=base, headers=AUTH, timeout=10, trust_env=False) as client:
        client.runner = runner
        yield client
    server.shutdown()
    server.server_close()


def _account(api, aid="gmail-1"):
    return api.put(f"/accounts/{aid}", json={"name": "a@x.com", "cookies": COOKIES, "proxy": PROXY})


def test_health(api):
    assert api.get("/health").json() == {"version": "test", "museOk": True, "browser": "chrome", "parallel": 1}


@pytest.mark.parametrize(
    ("headers", "code"),
    [
        ({"Authorization": ""}, 401),
        ({"Authorization": "Bearer wrong"}, 401),
        ({"Host": "evil.example"}, 403),
        ({"Origin": "https://evil.example"}, 403),
    ],
)
def test_requests_are_guarded(api, headers, code):
    response = api.get("/health", headers=headers)
    assert response.status_code == code
    assert response.json()["error"]


def test_compose_service_name_is_an_allowed_host(api):
    assert api.get("/health", headers={"Host": "tool-muse:8766"}).status_code == 200


def test_post_needs_json(api):
    response = api.post("/jobs", content=b"x", headers={"Content-Type": "text/plain"})
    assert response.status_code == 415
    assert api.post("/jobs", content=b"{not json", headers={"Content-Type": "application/json"}).status_code == 400


def test_account_put_then_get_without_secrets(api):
    first = _account(api)
    assert first.status_code == 200
    assert first.json()["changed"] == ["cookies", "proxy"]
    assert _account(api).json()["changed"] == []
    view = api.get("/accounts/gmail-1").json()
    assert view["status"] == "" and view["limitKind"] == ""
    assert "hatch" not in str(view) and "pass" not in str(view)
    assert api.get("/accounts/gmail-9").status_code == 404
    bad = api.put("/accounts/gmail-2", json={"cookies": [], "proxy": PROXY})
    assert bad.status_code == 400


def test_job_lifecycle_video_with_range_then_ack(api):
    _account(api)
    created = api.post("/jobs", json={"account_id": "gmail-1", "prompt": "cảnh A", "images": [PNG], "duration": 10, "ratio": "9:16"})
    jid = created.json()["id"]
    api.runner.schedule()  # engine giả chạy đồng bộ
    [job] = api.get("/jobs", params={"ids": f"{jid},missing"}).json()
    assert (job["status"], job["account"], job["width"], job["height"]) == ("done", "gmail-1", 720, 1280)

    video = api.get(f"/jobs/{jid}/video")
    assert video.status_code == 200
    assert video.headers["content-type"] == "video/mp4"
    assert video.content == b"mp4"
    part = api.get(f"/jobs/{jid}/video", headers={"Range": "bytes=1-"})
    assert part.status_code == 206
    assert part.content == b"p4"
    assert api.get(f"/jobs/{jid}/video", headers={"Range": "bytes=9-"}).status_code == 416

    assert api.post(f"/jobs/{jid}/ack", json={}).json() == {"ok": True}
    assert api.get("/jobs", params={"ids": jid}).json() == []
    assert api.get(f"/jobs/{jid}/video").status_code == 404


def test_an_image_job_is_served_at_file_with_its_type(api):
    _account(api)
    jid = api.post("/jobs", json={"account_id": "gmail-1", "prompt": "ảnh A", "kind": "image", "ratio": "9:16"}).json()["id"]
    api.runner.schedule()
    [job] = api.get("/jobs", params={"ids": jid}).json()
    assert (job["status"], job["kind"], job["contentType"]) == ("done", "image", "image/webp")
    image = api.get(f"/jobs/{jid}/file")
    assert (image.status_code, image.headers["content-type"], image.content) == (200, "image/webp", b"RIFFwebp")
    assert api.get(f"/jobs/{jid}/video").status_code == 404
    assert api.post("/jobs", json={"account_id": "gmail-1", "prompt": "x", "kind": "gif"}).status_code == 400


def test_a_video_job_is_also_served_at_file(api):
    _account(api)
    jid = api.post("/jobs", json={"account_id": "gmail-1", "prompt": "cảnh A"}).json()["id"]
    api.runner.schedule()
    video = api.get(f"/jobs/{jid}/file")
    assert (video.status_code, video.headers["content-type"], video.content) == (200, "video/mp4", b"mp4")


def test_new_job_for_a_resting_account_is_409_with_the_limit(api):
    _account(api)
    jid = api.post("/jobs", json={"account_id": "gmail-1", "prompt": "QUOTA"}).json()["id"]
    api.runner.schedule()
    assert api.get("/jobs", params={"ids": jid}).json()[0]["errorKind"] == "quota"
    response = api.post("/jobs", json={"account_id": "gmail-1", "prompt": "cảnh B"})
    assert response.status_code == 409
    body = response.json()
    assert body["errorKind"] == "quota"
    assert body["limitReason"] == "limit tuần"
    assert body["limitUntil"] > 0


def test_bad_job_is_400_and_unknown_routes_are_404(api):
    _account(api)
    assert api.post("/jobs", json={"account_id": "gmail-1", "prompt": ""}).status_code == 400
    assert api.get("/nothing").status_code == 404
    assert api.post("/jobs/j-missing/ack", json={}).status_code == 404
    assert api.get("/accounts/gmail-1/check").status_code == 405


def test_cancel_and_check(api):
    _account(api)
    jid = api.post("/jobs", json={"account_id": "gmail-1", "prompt": "cảnh A"}).json()["id"]
    assert api.post(f"/jobs/{jid}/cancel", json={}).json() == {"ok": True}
    assert api.get("/jobs", params={"ids": jid}).json()[0]["status"] == "cancelled"
    assert api.post("/accounts/gmail-1/check", json={}).json()["status"] == "ready"
