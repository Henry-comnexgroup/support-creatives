import pytest

from app.modules.identity.service_auth import safe_next


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, "/"),
        ("", "/"),
        ("/users?trang=2", "/users?trang=2"),
        ("//evil.com", "/"),
        ("/\\evil.com", "/"),
        ("https://evil.com", "/"),
        ("javascript:alert(1)", "/"),
        ("/login", "/"),
        ("/a\r\nSet-Cookie: x=1", "/"),
    ],
)
def test_only_internal_paths_are_followed(value: str | None, expected: str) -> None:
    assert safe_next(value) == expected
