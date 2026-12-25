"""MCP tokens: the parts that need no database."""

import pytest

from app.modules.mcp import tokens


def test_a_new_token_has_the_prefix_and_enough_randomness() -> None:
    first, second = tokens.new_token(), tokens.new_token()
    assert first.startswith("scm_")
    assert len(first) >= 4 + 43  # 32 random bytes, url-safe base64
    assert first != second


def test_only_a_sha256_of_the_token_is_kept() -> None:
    token = tokens.new_token()
    digest = tokens.hash_token(token)
    assert len(digest) == 64
    assert token not in digest
    assert digest == tokens.hash_token(token)


def test_the_display_prefix_is_the_first_eight_characters() -> None:
    assert tokens.display_prefix("scm_abcdef123") == "scm_abcd"


@pytest.mark.parametrize(
    ("raw", "expected"), [("  Laptop  Vũ ", "Laptop Vũ"), ("A" * 60, "A" * 60)]
)
def test_labels_are_trimmed_and_spaces_collapsed(raw: str, expected: str) -> None:
    assert tokens.clean_label(raw) == expected


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        ("", "Hãy đặt nhãn cho token."),
        ("   ", "Hãy đặt nhãn cho token."),
        ("A" * 61, "Nhãn tối đa 60 ký tự."),
    ],
)
def test_bad_labels_are_refused(raw: str, message: str) -> None:
    with pytest.raises(tokens.TokenError) as error:
        tokens.clean_label(raw)
    assert error.value.message == message
