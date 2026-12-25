"""muse-bridge B4: what a message may carry to tool-muse."""

import base64

import pytest

from app.modules.media.models import MediaItem
from app.modules.muse_bridge.payload import PayloadError, check, data_url


def item(name: str, kind: str = "image", fmt: str = "jpeg") -> MediaItem:
    return MediaItem(original_name=name, kind=kind, format=fmt)


def test_text_and_up_to_nine_images_pass_in_order():
    images = [item(f"{n}.jpg") for n in range(9)]
    payload = check("  Cảnh A  ", images)
    assert payload.prompt == "Cảnh A"
    assert [i.original_name for i in payload.images] == [f"{n}.jpg" for n in range(9)]


@pytest.mark.parametrize(
    ("body", "media", "message"),
    [
        ("", [], "cần chữ mô tả video"),
        ("x", [item("clip.mp4", "video", "mp4")], "không nhận video: clip.mp4"),
        (
            "x",
            [item("a.gif", fmt="gif"), item("b.heic", fmt="heic")],
            "JPG, PNG, WEBP: a.gif, b.heic",
        ),
        ("x", [item(f"{n}.png", fmt="png") for n in range(10)], "tối đa 9 ảnh"),
    ],
)
def test_what_muse_cannot_take(body, media, message):
    with pytest.raises(PayloadError, match=message):
        check(body, media)


def test_data_url(tmp_path):
    path = tmp_path / "a.webp"
    path.write_bytes(b"RIFFwebp")
    assert (
        data_url(path, item("a.webp", fmt="webp"))
        == "data:image/webp;base64," + base64.b64encode(b"RIFFwebp").decode()
    )
