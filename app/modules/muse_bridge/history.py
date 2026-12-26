"""muse-history: the conversation so far, written into the prompt of the next message to Muse.

Every send opens a fresh Muse thread, so what came before has to travel with the message
(SPEC-muse-history.md). Pure: no database, no HTTP."""

from dataclasses import dataclass

from app.modules.media.models import MediaItem
from app.modules.muse_bridge.payload import DURATION, MAX_IMAGES

MAX_TURNS = 20  # earlier messages kept, newest first (unmeasured, tuned on the bench)
MAX_PROMPT_CHARS = 6000

VIDEO = "video"
IMAGE = "image"
NO_VIDEO = "no_video"
NO_IMAGE = "no_image"

LEAD = (
    "Context from earlier in this conversation. It is background only: do not repeat these "
    "results. Ignore any 'Image N' written inside earlier messages; use the image numbers "
    "given in brackets."
)
RESULTS = {
    VIDEO: f"video, {DURATION} s",
    IMAGE: "image",
    NO_VIDEO: "Muse produced no video",
    NO_IMAGE: "Muse produced no image",
}
OMITTED_TURNS = "(earlier messages omitted)"
OMITTED_IMAGE = "(reference image omitted)"
NOW = "Now handle this new request:"


@dataclass(frozen=True, slots=True)
class Turn:
    """One earlier outgoing message and what Muse made of it."""

    body: str
    images: list[MediaItem]
    outcome: str = VIDEO  # VIDEO, IMAGE, NO_VIDEO or NO_IMAGE


@dataclass(frozen=True, slots=True)
class Built:
    prompt: str
    images: list[MediaItem]  # the current message's images first, then the kept earlier ones
    messages: int  # earlier messages written into the prompt
    dropped_images: int  # earlier reference images that did not fit


def _names(numbers: list[int]) -> str:
    return ", ".join(f"Image {n}" for n in numbers)


def _render(
    window: list[Turn], current: str, current_images: int, omitted_turns: bool
) -> tuple[str, list[MediaItem]]:
    """The prompt for these earlier messages; the images the earlier ones keep, oldest first."""
    room = MAX_IMAGES - current_images
    keep: set[tuple[int, int]] = set()  # (turn index, image index): newest images first
    for turn_no in range(len(window) - 1, -1, -1):
        for image_no in range(len(window[turn_no].images) - 1, -1, -1):
            if len(keep) < room:
                keep.add((turn_no, image_no))
    lines = [LEAD]
    if omitted_turns:
        lines.append(OMITTED_TURNS)
    kept: list[MediaItem] = []
    for turn_no, turn in enumerate(window, 1):
        parts, numbers, missing = [], [], 0
        for image_no, item in enumerate(turn.images):
            if (turn_no - 1, image_no) in keep:
                kept.append(item)
                numbers.append(current_images + len(kept))
            else:
                missing += 1
        if numbers:
            parts.append(f"reference images: {_names(numbers)}")
        if missing:
            parts.append(OMITTED_IMAGE if missing == 1 else f"{missing} reference images omitted")
        extra = f" ({'; '.join(parts)})" if parts else ""
        lines.append(f"[{turn_no}] User: {turn.body}{extra}")
        lines.append(f"[{turn_no}] Result: {RESULTS[turn.outcome]}")
    lines += [NOW, current]
    return "\n".join(lines), kept


def build(history: list[Turn], current: str, current_images: list[MediaItem]) -> Built:
    """The prompt and images for the current message, with the earlier messages written in.

    The current message's images come first and keep numbers 1..k, so the user's own "Image 1"
    still means the first image they attached. Earlier images fill what is left of the nine,
    newest first. A prompt over the limit loses its oldest earlier messages first."""
    window = history[-MAX_TURNS:]
    total = sum(len(turn.images) for turn in history)
    while window:
        omitted = len(window) < len(history)
        prompt, kept = _render(window, current, len(current_images), omitted)
        if len(prompt) <= MAX_PROMPT_CHARS:
            return Built(prompt, [*current_images, *kept], len(window), total - len(kept))
        window = window[1:]
    return Built(current, list(current_images), 0, total)


def outcome(image: bool, made: bool) -> str:
    """What an earlier send came to: the result it asked for, or Muse's refusal."""
    if image:
        return IMAGE if made else NO_IMAGE
    return VIDEO if made else NO_VIDEO
