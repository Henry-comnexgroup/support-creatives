import pytest

from app.modules.xpaths.validation import (
    MAX_CODE,
    MAX_VALUE,
    XPathCodeError,
    XPathValueError,
    slugify_description,
    validate_code,
    validate_group,
    validate_value,
)


@pytest.mark.parametrize(
    "code",
    [
        "gmail.login.email_input",
        "a1.b_2",
        "gmail.2fa.code",
        "ab.cd",
        "x" * 50 + "." + "y" * (MAX_CODE - 51),
    ],
)
def test_good_codes_are_accepted(code: str) -> None:
    assert validate_code(code) == code


def test_code_is_trimmed() -> None:
    assert validate_code("  gmail.login.next  \n") == "gmail.login.next"


@pytest.mark.parametrize(
    "code",
    [
        "",
        "   ",
        "gmail",
        "Gmail.login",
        "gmail.Login",
        "gmail..login",
        ".gmail.login",
        "gmail.login.",
        "1gmail.login",
        "gmail login.x",
        "gmail-login.x",
        "gmail.đăng_nhập",
        "gmail.login/x",
        "x" * 50 + "." + "y" * (MAX_CODE - 50),
    ],
)
def test_bad_codes_are_refused(code: str) -> None:
    with pytest.raises(XPathCodeError):
        validate_code(code)


def test_code_errors_say_what_to_do() -> None:
    with pytest.raises(XPathCodeError, match="Nhập mã định danh"):
        validate_code("  ")
    with pytest.raises(XPathCodeError, match="tối đa 100 ký tự"):
        validate_code("a." + "b" * 100)
    with pytest.raises(XPathCodeError, match=r"gmail\.login\.email_input"):
        validate_code("Gmail")


@pytest.mark.parametrize(
    "value",
    [
        '//input[@type="email"]',
        "//button[contains(., 'Tiếp theo')]",
        "(//a)[1]",
        "(//a)[last()]",
        "//div[@aria-label='Đăng nhập']",
        "//td[normalize-space(.)='x']",
        "//a/following-sibling::b[1]",
        "//a/ancestor::div[1]",
        "//*[@id='identifierId']",
        "//div[starts-with(@class,'x') and not(@hidden)]",
        "//li[position()<=3]",
        "//td[text()='Đăng nhập']",
        "//text()",
        "//a[not(@hidden) and position() > 1]",
        "//a[@x and (@y or @z)]",
        "//div[@class=\"a\" or @id='b']//span",
        "//a[string-length(.)-1 > 2]",
        "//a[translate(@x, 'ABC', 'abc')='x']",
        "//a[contains(@title, 'a:b(c)')]",  # colon and parenthesis inside a quoted string
        "//a[contains(., 'lower-case(x)')]",
        "//a[@href='$x']",
        "//*[local-name()='path']",
        "//a[count(b)-count(c) > 0]",
        "//comment()",
        "//a[processing-instruction('x')]",
        "  //a  \n",
    ],
)
def test_ordinary_xpaths_are_accepted(value: str) -> None:
    assert validate_value(value) == value.strip()


def test_the_value_keeps_its_case_and_inner_spaces() -> None:
    assert validate_value("  //A[@Id = 'XyZ']  ") == "//A[@Id = 'XyZ']"


@pytest.mark.parametrize(
    "value",
    ["//div[", "//", "div[@", "//a[@id=]", "//a b", "//a[1", "//a[@id='x]", "//a)", "//a\x00"],
)
def test_wrong_syntax_is_refused(value: str) -> None:
    with pytest.raises(XPathValueError, match="Cú pháp XPath không đúng"):
        validate_value(value)


@pytest.mark.parametrize(
    ("value", "function"),
    [
        ("//a[lower-case(.)='x']", "lower-case"),
        ("//a[matches(., 'x')]", "matches"),
        ("//a[ends-with(@href,'x')]", "ends-with"),
        ("//a[upper-case(@x)='X']", "upper-case"),
        ("//a[replace(., 'a', 'b')]", "replace"),
        ("//a[foo(.)]", "foo"),
        ("//a[b[lower-case(.)='x']]", "lower-case"),
    ],
)
def test_functions_outside_xpath_1_0_are_refused_wherever_they_sit(
    value: str, function: str
) -> None:
    with pytest.raises(XPathValueError) as error:
        validate_value(value)

    assert f"Hàm {function}()" in str(error.value) and "XPath 1.0" in str(error.value)


@pytest.mark.parametrize(
    ("value", "prefix"),
    [
        ("//svg:path", "svg"),
        ("//a[svg:path]", "svg"),
        ("//a/@xlink:href", "xlink"),
        ("//a[re:test(., 'x')]", "re"),
        ("//a[fn:contains(., 'x')]", "fn"),
    ],
)
def test_undeclared_prefixes_are_refused_wherever_they_sit(value: str, prefix: str) -> None:
    with pytest.raises(XPathValueError) as error:
        validate_value(value)

    assert f"'{prefix}:'" in str(error.value) and "local-name()" in str(error.value)


@pytest.mark.parametrize("value", ["$x", "//a[$x]", "//a[@id=$id]"])
def test_variables_are_refused(value: str) -> None:
    with pytest.raises(XPathValueError, match="biến"):
        validate_value(value)


def test_empty_and_too_long_values_are_refused() -> None:
    with pytest.raises(XPathValueError, match="Nhập giá trị XPath"):
        validate_value("   ")
    with pytest.raises(XPathValueError, match=r"tối đa 2\.000 ký tự"):
        validate_value("//a[@x='" + "y" * MAX_VALUE + "']")


def test_the_longest_allowed_value_is_accepted() -> None:
    prefix, suffix = "//a[@x='", "']"
    value = prefix + "y" * (MAX_VALUE - len(prefix) - len(suffix)) + suffix

    assert len(value) == MAX_VALUE and validate_value(value) == value


# ---------- group and generated part ----------


@pytest.mark.parametrize("group", ["gmail", "google_ads", "a1", "g" * 30])
def test_good_groups_are_accepted(group: str) -> None:
    assert validate_group(group) == group


def test_group_is_trimmed() -> None:
    assert validate_group("  gmail \n") == "gmail"


@pytest.mark.parametrize(
    "group",
    ["", "  ", "Gmail", "1gmail", "_gmail", "gmail.login", "gmail-ads", "gmaíl", "a b", "g" * 31],
)
def test_bad_groups_are_refused(group: str) -> None:
    with pytest.raises(XPathCodeError):
        validate_group(group)


def test_group_errors_are_in_vietnamese() -> None:
    for group, text in (("", "Nhập nhóm"), ("g" * 31, "tối đa 30"), ("Gmail", "chữ thường")):
        with pytest.raises(XPathCodeError, match=text):
            validate_group(group)


@pytest.mark.parametrize(
    ("text", "slug"),
    [
        ("Ô nhập email ở trang đăng nhập", "o_nhap_email_o_trang_dang_nhap"),
        ("Đăng nhập", "dang_nhap"),
        ("ĐĂNG  NHẬP!!", "dang_nhap"),
        ("  Nút 'Tiếp theo' (bước 2)  ", "nut_tiep_theo_buoc_2"),
        ("a__b--c", "a_b_c"),
        ("!!!", "xpath"),
        ("", "xpath"),
        ("   ", "xpath"),
        ("日本語", "xpath"),
        ("2fa code", "2fa_code"),
    ],
)
def test_slugify_description(text: str, slug: str) -> None:
    assert slugify_description(text) == slug


def test_a_long_description_is_cut_at_the_last_underscore_within_40() -> None:
    text = "mot hai ba bon nam sau bay tam chin muoi mot"  # 44 characters

    slug = slugify_description(text)

    assert slug == "mot_hai_ba_bon_nam_sau_bay_tam_chin_muoi"
    assert len(slug) <= 40


def test_a_word_ending_exactly_at_40_stays_whole() -> None:
    assert slugify_description("a" * 30 + " " + "b" * 9 + " cc") == "a" * 30 + "_" + "b" * 9


def test_a_word_longer_than_40_is_cut_hard() -> None:
    assert slugify_description("x" * 100) == "x" * 40
    assert slugify_description("x" * 100 + " y") == "x" * 40


def test_the_longest_possible_code_is_a_valid_code() -> None:
    code = f"{'g' * 30}.{slugify_description('word ' * 30)}_99"

    assert validate_code(code) == code
