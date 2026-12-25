"""muse-bridge B5: the tool-muse client against the in-memory fake."""

import io

import pytest

from app.modules.muse_bridge.client import AccountRestingError, ToolMuseClient, ToolMuseError
from tests.support.tool_muse_fake import TOKEN, FakeToolMuse

COOKIES = [{"name": "hatch_sess", "value": "s", "domain": ".muse.ai", "path": "/"}]


@pytest.fixture
def fake() -> FakeToolMuse:
    return FakeToolMuse()


@pytest.fixture
def client(fake: FakeToolMuse) -> ToolMuseClient:
    return ToolMuseClient("http://tool-muse:8766/", TOKEN, transport=fake.transport())


def test_every_request_carries_the_token_and_no_origin(client, fake):
    client.health()
    client.put_account("gmail-1", "a@gmail.com", COOKIES, "socks5://u:p@h:1")
    request = fake.requests[-1]
    assert request.headers["authorization"] == f"Bearer {TOKEN}"
    assert "origin" not in request.headers
    assert str(request.url) == "http://tool-muse:8766/accounts/gmail-1"


def test_a_job_round_trip(client, fake):
    client.put_account("gmail-1", "a@gmail.com", COOKIES, "socks5://u:p@h:1")
    jid = client.submit(
        "gmail-1", "cảnh A", ["data:image/png;base64,AAAA"], duration=10, ratio="9:16", ref="msg-7"
    )
    assert fake.submitted() == [
        {
            "account_id": "gmail-1",
            "prompt": "cảnh A",
            "images": ["data:image/png;base64,AAAA"],
            "duration": 10,
            "ratio": "9:16",
            "ref": "msg-7",
            "kind": "video",
        }
    ]
    fake.finish(jid, b"video!")
    [job] = client.jobs([jid, "j-missing"])
    assert (job["status"], job["width"], job["height"]) == ("done", 720, 1280)
    out = io.BytesIO()
    assert client.download(jid, out) == "video/mp4"
    assert out.getvalue() == b"video!"
    client.ack(jid)
    assert fake.acked == [jid]
    assert client.jobs([]) == []


def test_an_image_job_sends_its_kind_without_a_duration(client, fake):
    client.put_account("gmail-1", "a@gmail.com", COOKIES, "socks5://u:p@h:1")
    jid = client.submit("gmail-1", "ảnh A", [], kind="image", ratio="1:1", ref="msg-8")
    [sent] = fake.submitted()
    assert (sent["kind"], sent["ratio"], "duration" in sent) == ("image", "1:1", False)
    fake.finish_image(jid, b"RIFFwebp")
    out = io.BytesIO()
    assert client.download(jid, out) == "image/webp"
    assert out.getvalue() == b"RIFFwebp"


def test_a_video_job_says_its_kind(client, fake):
    client.put_account("gmail-1", "a@gmail.com", COOKIES, "socks5://u:p@h:1")
    client.submit("gmail-1", "cảnh A", [], duration=10, ratio="9:16", ref="")
    assert fake.submitted()[0]["kind"] == "video"


def test_a_resting_account_raises_with_the_limit(client, fake):
    client.put_account("gmail-1", "a@gmail.com", COOKIES, "p")
    fake.rest("gmail-1", "quota", until=1893456000, reason="limit tuần", msg="weekly limit")
    with pytest.raises(AccountRestingError) as resting:
        client.submit("gmail-1", "x", [], duration=10, ratio="9:16", ref="")
    assert resting.value.info["errorKind"] == "quota"
    assert resting.value.info["limitReason"] == "limit tuần"


@pytest.mark.parametrize(
    ("setup", "kind", "text"),
    [
        (
            lambda f: setattr(f, "down", True),
            "unreachable",
            "Không kết nối được tool-muse ở http://tool-muse:8766",
        ),
        (lambda f: setattr(f, "token", "other"), "auth", "Token tool-muse không khớp"),
    ],
)
def test_connection_and_token_problems(client, fake, setup, kind, text):
    setup(fake)
    with pytest.raises(ToolMuseError) as error:
        client.health()
    assert error.value.kind == kind
    assert text in str(error.value)
    assert TOKEN not in str(error.value)


def test_bad_input_and_missing_things(client, fake):
    with pytest.raises(ToolMuseError) as bad:
        client.put_account("gmail-1", "a", [{"name": "datr", "value": "d"}], "p")
    assert (bad.value.kind, str(bad.value)) == (
        "bad_request",
        "tool-muse báo lỗi: Cookie không có hatch_sess: nick chưa đăng nhập muse.ai.",
    )
    with pytest.raises(ToolMuseError) as missing:
        client.account("gmail-9")
    assert missing.value.kind == "not_found"
    with pytest.raises(ToolMuseError, match="chưa có kết quả"):
        client.download("j-9", io.BytesIO())
