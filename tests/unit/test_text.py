import pytest

from app.text import search_key


@pytest.mark.parametrize(
    ("raw", "key"),
    [
        ("Đỗ Ngọc Ân", "do ngoc an"),
        ("ĐỖ", "do"),
        ("Võ  Thành An", "vo  thanh an"),
        ("", ""),
        (None, ""),
    ],
)
def test_search_key_drops_case_and_vietnamese_accents(raw: str | None, key: str) -> None:
    assert search_key(raw) == key
