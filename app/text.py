"""Text helpers shared by every module."""

import unicodedata


def search_key(value: str | None) -> str:
    """Lowercase, Vietnamese accents removed (đ → d): "Đỗ Ngọc Ân" → "do ngoc an"."""
    if not value:
        return ""
    value = value.replace("đ", "d").replace("Đ", "D")
    decomposed = unicodedata.normalize("NFD", value)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).lower()
