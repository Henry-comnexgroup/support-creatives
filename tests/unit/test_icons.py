import re

import pytest

from app.web.render import icon


def test_icon_is_inline_svg_without_licence_comment_or_fixed_size() -> None:
    svg = str(icon("house"))

    assert svg.startswith('<svg class="ico" aria-hidden="true" focusable="false"')
    assert "@license" not in svg
    assert 'width="24"' not in svg
    assert 'stroke="currentColor"' in svg


def test_icon_accepts_an_extra_class() -> None:
    assert str(icon("x", "ico sm")).startswith('<svg class="ico sm"')


@pytest.mark.parametrize("name", ["../config", "House", "nope-not-an-icon"])
def test_unknown_or_unsafe_icon_names_fail_loudly(name: str) -> None:
    with pytest.raises((ValueError, FileNotFoundError)):
        icon(name)


@pytest.mark.parametrize("name", ["copy", "app-window", "mail", "square"])
def test_inner_shapes_keep_their_own_size(name: str) -> None:
    svg = str(icon(name))
    root, inner = svg.split(">", 1)

    assert re.search(r'\swidth="', root) is None  # stroke-width is fine
    assert "<rect" in inner
    assert re.search(r'<rect[^>]*\swidth="', inner)  # the rect keeps its size


def test_datetime_filter_shows_vietnam_time() -> None:
    from datetime import UTC, datetime

    from app.web.render import format_datetime

    assert format_datetime(datetime(2026, 12, 24, 17, 30, tzinfo=UTC)) == "25/12/2026 00:30"
    assert format_datetime(None) == "—"
