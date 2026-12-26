"""muse-bridge B4: what a message may carry to tool-muse."""

import base64

import pytest

from app.modules.media.models import MediaItem
from app.modules.muse_bridge.payload import PayloadError, check, data_url, result_name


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


def test_an_image_send_needs_words_and_takes_images_like_a_video():
    with pytest.raises(PayloadError, match="cần chữ mô tả ảnh"):
        check("", [item("a.jpg")], kind="image")
    assert len(check("ảnh A", [item("a.jpg")], kind="image").images) == 1


@pytest.mark.parametrize(
    ("kind", "content_type", "name"),
    [
        ("video", "video/mp4", "muse-3-7.mp4"),
        ("image", "image/webp", "muse-3-7.webp"),
        ("image", "image/png", "muse-3-7.png"),
        ("image", "image/jpeg", "muse-3-7.jpg"),
        ("image", "", "muse-3-7.webp"),
    ],
)
def test_result_name(kind, content_type, name):
    assert result_name(3, 7, kind, content_type) == name
