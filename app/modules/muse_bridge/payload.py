"""What a message may carry to tool-muse, and the data tool-muse wants (images, proxy line)."""

import base64
from dataclasses import dataclass
from pathlib import Path

from app.modules.media.models import MediaItem

MAX_IMAGES = 9  # tool-muse's engine attaches at most 9 reference images
IMAGE_FORMATS = {"jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}
DURATION = 10  # seconds, fixed as in the process (decided 2026-12-25)


class PayloadError(ValueError):
    """The message cannot go to Muse as it is; the text says why (shown under the message)."""


@dataclass(frozen=True, slots=True)
class Payload:
    prompt: str
    images: list[MediaItem]


def check(body: str, media: list[MediaItem]) -> Payload:
    prompt = (body or "").strip()
    if not prompt:
        raise PayloadError("Muse cần chữ mô tả video: gõ prompt rồi gửi lại.")
    videos = [item.original_name for item in media if item.kind != "image"]
    if videos:
        raise PayloadError("Muse chỉ nhận ảnh tham chiếu, không nhận video: " + ", ".join(videos))
    others = [item.original_name for item in media if item.format not in IMAGE_FORMATS]
    if others:
        raise PayloadError("Muse chỉ nhận ảnh JPG, PNG, WEBP: " + ", ".join(others))
    if len(media) > MAX_IMAGES:
        raise PayloadError(f"Muse nhận tối đa {MAX_IMAGES} ảnh tham chiếu mỗi tin.")
    return Payload(prompt, list(media))


def data_url(path: Path, item: MediaItem) -> str:
    """The image as tool-muse takes it: data:image/<format>;base64,<bytes>."""
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{IMAGE_FORMATS[item.format]};base64,{encoded}"
