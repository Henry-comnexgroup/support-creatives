"""What a message may carry to tool-muse, and the data tool-muse wants (images, proxy line)."""

import base64
from dataclasses import dataclass
from pathlib import Path

from app.modules.media.models import MediaItem

MAX_IMAGES = 9  # tool-muse's engine attaches at most 9 reference images
IMAGE_FORMATS = {"jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}
DURATION = 10  # seconds, fixed as in the process (decided 2026-12-25)
RESULT_EXT = {"image/webp": "webp", "image/png": "png", "image/jpeg": "jpg", "video/mp4": "mp4"}


class PayloadError(ValueError):
    """The message cannot go to Muse as it is; the text says why (shown under the message)."""


@dataclass(frozen=True, slots=True)
class Payload:
    prompt: str
    images: list[MediaItem]


def check(body: str, media: list[MediaItem], kind: str = "video") -> Payload:
    """Video and image sends take the same: words, then 0-9 JPG/PNG/WEBP references (D36: the
    spike showed Muse uses references for images too)."""
    prompt = (body or "").strip()
    if not prompt:
        what = "ảnh" if kind == "image" else "video"
        raise PayloadError(f"Muse cần chữ mô tả {what}: gõ prompt rồi gửi lại.")
    videos = [item.original_name for item in media if item.kind != "image"]
    if videos:
        raise PayloadError("Muse chỉ nhận ảnh tham chiếu, không nhận video: " + ", ".join(videos))
    others = [item.original_name for item in media if item.format not in IMAGE_FORMATS]
    if others:
        raise PayloadError("Muse chỉ nhận ảnh JPG, PNG, WEBP: " + ", ".join(others))
    if len(media) > MAX_IMAGES:
        raise PayloadError(f"Muse nhận tối đa {MAX_IMAGES} ảnh tham chiếu mỗi tin.")
    return Payload(prompt, list(media))


def result_name(conversation_id: int, message_id: int, kind: str, content_type: str) -> str:
    """The file name a finished job is stored under: muse-<conversation>-<message>.<ext>."""
    ext = "mp4" if kind == "video" else RESULT_EXT.get(content_type, "webp")
    if ext == "mp4" and kind != "video":
        ext = "webp"
    return f"muse-{conversation_id}-{message_id}.{ext}"


def data_url(path: Path, item: MediaItem) -> str:
    """The image as tool-muse takes it: data:image/<format>;base64,<bytes>."""
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{IMAGE_FORMATS[item.format]};base64,{encoded}"
