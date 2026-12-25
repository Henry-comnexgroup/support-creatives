import pytest

from app.modules.chat.naming import TitleError, normalize_title, numbered, system_title, title_key


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("Đơn áo beige", "Đơn áo beige"), ("  đơn ÁO  ", "đơn ÁO"), ("a" * 100, "a" * 100)],
)
def test_titles_lose_only_the_spaces_around_them(raw: str, expected: str) -> None:
    assert normalize_title(raw) == expected


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        ("", "Tên hội thoại không được để trống."),
        ("   ", "Tên hội thoại không được để trống."),
        ("a" * 101, "Tên hội thoại tối đa 100 ký tự."),
    ],
)
def test_empty_or_long_titles_are_refused(raw: str, message: str) -> None:
    with pytest.raises(TitleError) as caught:
        normalize_title(raw)

    assert str(caught.value) == message


def test_the_key_ignores_case_and_surrounding_spaces() -> None:
    assert title_key(" Đơn ÁO beige ") == title_key("đơn áo BEIGE") == "đơn áo beige"


def test_the_system_title_is_the_next_number() -> None:
    assert system_title(0, set()) == "Hội thoại 1"
    assert system_title(2, {"hội thoại 1", "hội thoại 2"}) == "Hội thoại 3"


def test_the_system_title_skips_numbers_the_user_already_took() -> None:
    taken = {"hội thoại 1", "hội thoại 2", "đơn áo", "hội thoại 4"}

    assert system_title(len(taken), taken) == "Hội thoại 5"
    assert system_title(2, {"hội thoại 3", "x"}) == "Hội thoại 4"


def test_numbered_adds_a_number_when_the_name_is_taken() -> None:
    assert numbered("Hội thoại mẫu", set()) == "Hội thoại mẫu"
    assert numbered("Hội thoại mẫu", {"hội thoại mẫu"}) == "Hội thoại mẫu 2"
    assert numbered("Hội thoại mẫu", {"hội thoại mẫu", "hội thoại mẫu 2"}) == "Hội thoại mẫu 3"
