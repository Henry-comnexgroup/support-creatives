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
