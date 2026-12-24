import pytest

from app.pagination import Page, parse_page


@pytest.mark.parametrize(
    ("number", "pages", "expected"),
    [
        (1, 3, [1, 2, 3]),
        (1, 10, [1, 2, 3, None, 10]),
        (6, 10, [1, None, 4, 5, 6, 7, 8, None, 10]),
        (10, 10, [1, None, 8, 9, 10]),
    ],
)
def test_page_numbers_with_gaps(number: int, pages: int, expected: list[int | None]) -> None:
    assert Page(items=[], total=pages * 50, number=number, per_page=50).numbers() == expected


@pytest.mark.parametrize(("raw", "page"), [(None, 1), ("3", 3), ("0", 1), ("-2", 1), ("abc", 1)])
def test_parse_page(raw: str | None, page: int) -> None:
    assert parse_page(raw) == page
