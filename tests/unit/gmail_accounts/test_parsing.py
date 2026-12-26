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


# ----- D38: email|password|code|cookie -----


def test_a_four_column_line_reads_the_code_and_the_cookie() -> None:
    parsed = parse_line("A@X.org | p#1 | CODE9 | c_user=1; xs=2")

    assert parsed == ParsedAccount("a@x.org", "p#1", "CODE9", "c_user=1; xs=2")
    assert "CODE9" not in repr(parsed) and "xs=2" not in repr(parsed)


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("a@x.org|p||", ParsedAccount("a@x.org", "p")),
        ("a@x.org|p|CODE|", ParsedAccount("a@x.org", "p", "CODE")),
        ("a@x.org|p||c_user=1", ParsedAccount("a@x.org", "p", "", "c_user=1")),
        # the cookie is the rest of the line, | and all
        (
            'a@x.org|p|c|[{"name":"a","value":"x|y","domain":".facebook.com"}]',
            ParsedAccount(
                "a@x.org", "p", "c", '[{"name":"a","value":"x|y","domain":".facebook.com"}]'
            ),
        ),
    ],
)
def test_four_column_lines_may_leave_the_code_or_the_cookie_out(
    line: str, expected: ParsedAccount
) -> None:
    assert parse_line(line) == expected


@pytest.mark.parametrize(
    ("line", "password"),
    [("a@x.org|p|w", "p|w"), ("a@x.org  p|w|", "p|w|"), ("a@x.org:p|w|x", "p|w|x")],
)
def test_fewer_than_three_bars_still_read_as_email_and_password(line: str, password: str) -> None:
    assert parse_line(line) == ParsedAccount("a@x.org", password)


@pytest.mark.parametrize(
    ("line", "reason"),
    [
        ("khong-phai-email|p|c|c_user=1", "Email không hợp lệ"),
        ("a@x.org||c|c_user=1", "Thiếu mật khẩu"),
        (f"a@x.org|{'x' * 201}|c|c_user=1", "Mật khẩu tối đa"),
        (f"a@x.org|p|{'m' * 501}|c_user=1", "Mã tối đa 500 ký tự"),
        ("a@x.org|p|c|khong-phai-cookie", "Không đọc được cookie"),
        ("a@x.org|p|c|[{]", "Không đọc được cookie"),
    ],
)
def test_bad_four_column_lines_say_why(line: str, reason: str) -> None:
    with pytest.raises(AccountLineError, match=reason):
        parse_line(line)


def test_a_bad_four_column_line_shows_only_the_email() -> None:
    ((_number, label, reason),) = parse_many("a@x.org|bi-mat|MA-BI-MAT|cookie-bi-mat").errors

    assert label == "a@x.org"
    assert "bi-mat" not in reason and "BI-MAT" not in reason


def test_parse_many_mixes_two_and_four_column_lines() -> None:
    result = parse_many("a@x.org  p1\nb@x.org|p2|C2|c_user=2\n")

    assert result.items == [
        (1, ParsedAccount("a@x.org", "p1")),
        (2, ParsedAccount("b@x.org", "p2", "C2", "c_user=2")),
    ]


# ----- D38, the user's file: email|password|cookie (2026-12-26) -----

SELLER = "hatch_sess=s1; datr=d1; dpr=2; wd=1280x720"


@pytest.mark.parametrize(
    "line",
    [
        f"a@x.org|mk#1|{SELLER}",
        f"A@X.org | mk#1 | {SELLER}",
        'a@x.org|mk#1|[{"name":"hatch_sess","value":"s1","domain":".muse.ai"}]',
    ],
)
def test_a_three_column_line_with_a_cookie_reads_email_password_cookie(line: str) -> None:
    parsed = parse_line(line)

    assert (parsed.email, parsed.password, parsed.code) == ("a@x.org", "mk#1", "")
    assert parsed.cookie == line.split("|", 2)[2].strip()


@pytest.mark.parametrize(
    ("line", "password"),
    [
        ("a@x.org|p|x=1", "p|x=1"),  # one name=value is too little to be a cookie
        ("a@x.org|p@ss:w|rd;1,2", "p@ss:w|rd;1,2"),  # not a cookie at all
        ("a@x.org|p|", "p|"),
        ("a@x.org:p|c_user=1; xs=2|", "p|c_user=1; xs=2|"),  # the first column is not an email
    ],
)
def test_two_bars_without_a_cookie_still_read_as_email_and_password(
    line: str, password: str
) -> None:
    assert parse_line(line) == ParsedAccount("a@x.org", password)


@pytest.mark.parametrize(
    ("line", "reason"),
    [
        (f"a@x.org||{SELLER}", "Thiếu mật khẩu"),
        (f"a@x.org|{'x' * 201}|{SELLER}", "Mật khẩu tối đa"),
    ],
)
def test_bad_three_column_lines_say_why(line: str, reason: str) -> None:
    with pytest.raises(AccountLineError, match=reason):
        parse_line(line)


def test_the_users_file_shape_reads_every_line() -> None:
    text = "\n".join(f"u{i}@x.org|mat-khau-{i}|{SELLER}" for i in range(8))

    result = parse_many(text)

    assert result.errors == []
    assert [item.cookie for _n, item in result.items] == [SELLER] * 8
