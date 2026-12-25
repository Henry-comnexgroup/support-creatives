import pytest

from app.modules.gmail_accounts.parsing import (
    MAX_LINES,
    AccountLineError,
    ParsedAccount,
    parse_line,
    parse_many,
    valid_email,
)


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("a@gmail.com|mat-khau-1", ParsedAccount("a@gmail.com", "mat-khau-1")),
        ("a@gmail.com:mat-khau-1", ParsedAccount("a@gmail.com", "mat-khau-1")),
        ("a@gmail.com;mat-khau-1", ParsedAccount("a@gmail.com", "mat-khau-1")),
        ("a@gmail.com,mat-khau-1", ParsedAccount("a@gmail.com", "mat-khau-1")),
        ("a@gmail.com\tmat-khau-1", ParsedAccount("a@gmail.com", "mat-khau-1")),
        ("  a@gmail.com  |  mat-khau-1  ", ParsedAccount("a@gmail.com", "mat-khau-1")),
        ("A.B@Gmail.COM|x", ParsedAccount("a.b@gmail.com", "x")),
        ("ten@congty.com.vn|x", ParsedAccount("ten@congty.com.vn", "x")),
    ],
)
def test_every_separator_is_recognised(line: str, expected: ParsedAccount) -> None:
    assert parse_line(line) == expected


@pytest.mark.parametrize(
    "password", ["a|b", "a:b", "a;b", "a,b", "a\tb", "p@ss:w|rd;1,2", "|dau", "cuoi|"]
)
def test_the_password_keeps_separator_characters(password: str) -> None:
    assert parse_line(f"a@gmail.com|{password}").password == password.strip()


def test_the_first_separator_wins() -> None:
    assert parse_line("a@gmail.com:pw|x") == ParsedAccount("a@gmail.com", "pw|x")


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        # D35: spaces separate too, as sellers paste `email  password`
        ("ten.mot@example.org  aB#cD#ef12", ParsedAccount("ten.mot@example.org", "aB#cD#ef12")),
        ("a@example.org p", ParsedAccount("a@example.org", "p")),
        ("a@example.org \t p", ParsedAccount("a@example.org", "p")),
        ("a@example.org\u00a0p", ParsedAccount("a@example.org", "p")),  # a pasted no-break space
        ("a@example.org | p", ParsedAccount("a@example.org", "p")),
        ("a@example.org ;  p", ParsedAccount("a@example.org", "p")),
        ("a@example.org : p", ParsedAccount("a@example.org", "p")),
        ("a@example.org  p w", ParsedAccount("a@example.org", "p w")),
        ("a@example.org  p|w", ParsedAccount("a@example.org", "p|w")),
        ("a@example.org p:w;x,y", ParsedAccount("a@example.org", "p:w;x,y")),
        ("a@example.org ||x", ParsedAccount("a@example.org", "|x")),
        ("a@example.org||x", ParsedAccount("a@example.org", "|x")),
        ("a@example.org|p w", ParsedAccount("a@example.org", "p w")),
    ],
)
def test_spaces_separate_the_email_from_the_password(line: str, expected: ParsedAccount) -> None:
    assert parse_line(line) == expected


def test_a_line_of_only_an_email_and_spaces_has_no_password() -> None:
    with pytest.raises(AccountLineError, match="Thiếu mật khẩu"):
        parse_line("a@example.org    ")


def test_parse_many_reads_space_separated_lines() -> None:
    result = parse_many("a@example.org  p#1\nb@example.org\tp 2\n")

    assert result.items == [
        (1, ParsedAccount("a@example.org", "p#1")),
        (2, ParsedAccount("b@example.org", "p 2")),
    ]


@pytest.mark.parametrize(
    ("line", "reason"),
    [
        ("khong-phai-email|pw", "Email không hợp lệ"),
        ("a@b|pw", "Email không hợp lệ"),
        ("@gmail.com|pw", "Email không hợp lệ"),
        ("a b@gmail.com|pw", "Email không hợp lệ"),
        ("a@gmail.com", "Thiếu mật khẩu"),
        ("a@gmail.com|", "Thiếu mật khẩu"),
        ("a@gmail.com|   ", "Thiếu mật khẩu"),
        ("|pw", "Email không hợp lệ"),
        (f"a@gmail.com|{'x' * 201}", "Mật khẩu tối đa"),
    ],
)
def test_bad_lines_say_why(line: str, reason: str) -> None:
    with pytest.raises(AccountLineError, match=reason):
        parse_line(line)


@pytest.mark.parametrize(
    ("value", "ok"),
    [
        ("a@gmail.com", True),
        ("a.b+c@sub.example.vn", True),
        ("o'brien@example.com", True),
        ("a@gmail", False),
        ("a@@gmail.com", False),
        ("a@-gmail.com", False),
        ("a@gmail..com", False),
        ("", False),
        ("a@" + "x" * 250 + ".com", False),
    ],
)
def test_valid_email(value: str, ok: bool) -> None:
    assert valid_email(value) is ok


def test_parse_many_numbers_lines_and_skips_blank_and_comments() -> None:
    result = parse_many("# danh sách\n\na@gmail.com|1\n  \nxxx\nb@gmail.com:2\n")

    assert result.items == [
        (3, ParsedAccount("a@gmail.com", "1")),
        (6, ParsedAccount("b@gmail.com", "2")),
    ]
    assert [number for number, _label, _reason in result.errors] == [5]
    assert "Email không hợp lệ" in result.errors[0][2]


@pytest.mark.parametrize(
    ("line", "shown"),
    [
        ("mat-khau-bi-mat|a@gmail.com", ""),  # order swapped: the head is the password
        ("khong-phai-email|mat-khau-bi-mat", ""),
        ("bi-mat-khong-co-dau-ngan", ""),
        ("a@gmail.com|", "a@gmail.com"),
        ("a@gmail.com", "a@gmail.com"),
        (f"A@Gmail.com|{'x' * 201}", "a@gmail.com"),
    ],
)
def test_error_lines_show_at_most_the_email_never_a_password(line: str, shown: str) -> None:
    ((_number, label, _reason),) = parse_many(line).errors

    assert label == shown
    assert "bi-mat" not in label and "x" * 10 not in label


def test_parse_many_accepts_exactly_the_limit_and_refuses_one_more() -> None:
    assert (
        len(parse_many("\n".join(f"u{i}@gmail.com|p" for i in range(MAX_LINES))).items) == MAX_LINES
    )

    with pytest.raises(AccountLineError, match=r"5\.000"):
        parse_many("\n".join(f"u{i}@gmail.com|p" for i in range(MAX_LINES + 1)))
