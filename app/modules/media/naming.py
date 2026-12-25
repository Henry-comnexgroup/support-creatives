"""Names in the media store: a file's name split from its extension (D31) and type names (D30).

Pure rules, no database. A stored name always has an extension (`storage.clean_name` gives one),
so renaming edits the part before it and keeps the extension as it is.
"""

import re
import unicodedata

from app.modules.media.sniff import EXTENSION

MAX_BASE = 200
MAX_SUFFIX = 10  # longer than this after the last dot is part of the name (as in clean_name)
MAX_TYPE_NAME = 50


class MediaNameError(ValueError):
    """A new file name that cannot be used; the message is shown under the field."""


class TypeNameError(ValueError):
    """A type name that cannot be used; the message is shown under the field."""


def split_name(name: str, fmt: str) -> tuple[str, str]:
    """("IMG_1234", ".jpg") for "IMG_1234.jpg"; a name without one gets its format's extension."""
    stem, dot, suffix = name.rpartition(".")
    if not dot or not stem or len(suffix) > MAX_SUFFIX:
        return name, f".{EXTENSION[fmt]}"
    return stem, f".{suffix}"


def _clean(raw: str) -> str:
    text = unicodedata.normalize("NFC", raw)
    text = re.sub(r"[/\\]", "", text)
    return "".join(c for c in text if unicodedata.category(c) != "Cc").strip()


def renamed(current: str, fmt: str, raw_base: str) -> str:
    """The new name: `raw_base` without folders or control characters, plus the old extension."""
    base = _clean(raw_base)
    if not base:
        raise MediaNameError("Tên tệp không được trống")
    if len(base) > MAX_BASE:
        raise MediaNameError(f"Tên tệp dài tối đa {MAX_BASE} ký tự")
    return base + split_name(current, fmt)[1]


def normalize_type_name(raw: str) -> str:
    name = unicodedata.normalize("NFC", raw).strip()
    if not name:
        raise TypeNameError("Tên loại không được trống")
    if len(name) > MAX_TYPE_NAME:
        raise TypeNameError(f"Tên loại dài tối đa {MAX_TYPE_NAME} ký tự")
    return name


def type_key(name: str) -> str:
    """What two type names are compared by: " Mẫu ÁO " and "mẫu áo" are the same type."""
    return unicodedata.normalize("NFC", name).strip().lower()
