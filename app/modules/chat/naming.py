"""Conversation titles: the system's "Hội thoại N", and the rules a user's title follows."""

MAX_TITLE = 100
SYSTEM_PREFIX = "Hội thoại"


class TitleError(ValueError):
    """A title that is empty or too long."""


def normalize_title(raw: str) -> str:
    title = (raw or "").strip()
    if not title:
        raise TitleError("Tên hội thoại không được để trống.")
    if len(title) > MAX_TITLE:
        raise TitleError(f"Tên hội thoại tối đa {MAX_TITLE} ký tự.")
    return title


def title_key(title: str) -> str:
    """What two titles are compared by: case and surrounding spaces ignored."""
    return title.strip().lower()


def system_title(count: int, taken: set[str]) -> str:
    """ "Hội thoại N" where N is the next ordinal, moved on past titles the user already took."""
    n = count + 1
    while title_key(f"{SYSTEM_PREFIX} {n}") in taken:
        n += 1
    return f"{SYSTEM_PREFIX} {n}"


def numbered(base: str, taken: set[str]) -> str:
    """`base`, or "`base` 2", "`base` 3"... when it is taken."""
    if title_key(base) not in taken:
        return base
    n = 2
    while title_key(f"{base} {n}") in taken:
        n += 1
    return f"{base} {n}"
