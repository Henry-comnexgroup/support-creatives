"""Check XPath codes and values before they are stored.

A value must be an XPath 1.0 expression, the language browsers (Camoucat included) evaluate.
It is never run: lxml only compiles it, which finds syntax errors, and the rest is read from
the text. Reading is needed because a function or prefix inside a `[...]` predicate is only
looked up when a node reaches it, so running the expression on a sample page would miss it.

Not checked: whether the expression finds anything on a real page, or whether a function gets
the right number of arguments.
"""

import re

from lxml import etree

MAX_CODE = 100
MAX_VALUE = 2000
_CODE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z0-9_]+)+$")
_LITERAL = re.compile(r"'[^']*'|\"[^\"]*\"")
_CALL = re.compile(r"(?<![\w.:$@-])([A-Za-z_][\w.-]*)\s*\(")
_PREFIX = re.compile(r"(?<![\w.:-])([A-Za-z_][\w.-]*):(?!:)(?=[A-Za-z_*])")
# XPath 1.0 core function library
FUNCTIONS = frozenset(
    {
        "last", "position", "count", "id", "local-name", "namespace-uri", "name",
        "string", "concat", "starts-with", "contains", "substring-before",
        "substring-after", "substring", "string-length", "normalize-space", "translate",
        "boolean", "not", "true", "false", "lang", "number", "sum", "floor", "ceiling", "round",
    }
)  # fmt: skip
# operators and node tests that look like a call: `a and (b)`, `text()`
_NOT_FUNCTIONS = frozenset(
    {"and", "or", "div", "mod", "text", "comment", "node", "processing-instruction"}
)


class XPathCodeError(ValueError):
    """The code is not usable; the message says why, in Vietnamese."""


class XPathValueError(ValueError):
    """The value is not usable; the message says why, in Vietnamese."""


def validate_code(code: str) -> str:
    code = code.strip()
    if not code:
        raise XPathCodeError("Nhập mã định danh.")
    if len(code) > MAX_CODE:
        raise XPathCodeError(f"Mã định danh tối đa {MAX_CODE} ký tự.")
    if not _CODE.match(code):
        raise XPathCodeError(
            "Mã định danh gồm chữ thường không dấu, số và dấu gạch dưới, các đoạn cách nhau "
            "bằng dấu chấm, ít nhất 2 đoạn, đoạn đầu bắt đầu bằng chữ cái. "
            "Ví dụ: gmail.login.email_input."
        )
    return code


def validate_value(value: str) -> str:
    value = value.strip()
    if not value:
        raise XPathValueError("Nhập giá trị XPath.")
    if len(value) > MAX_VALUE:
        raise XPathValueError("Giá trị XPath tối đa 2.000 ký tự.")
    try:
        etree.XPath(value)  # compiles only; nothing is evaluated
    except (etree.XPathSyntaxError, ValueError):
        raise XPathValueError(
            "Cú pháp XPath không đúng: kiểm tra ngoặc, dấu nháy và dấu [ ]."
        ) from None
    except etree.XPathError:
        raise XPathValueError("Biểu thức XPath không hợp lệ.") from None
    # Syntax is valid, so every quote is paired: drop quoted text before reading the rest.
    bare = _LITERAL.sub("''", value)
    if "$" in bare:
        raise XPathValueError("Không dùng được biến ($...) trong XPath.")
    if prefix := _PREFIX.search(bare):
        raise XPathValueError(
            f"Tiền tố '{prefix.group(1)}:' chưa khai báo nên trình duyệt không chạy được. "
            "Dùng local-name() thay thế, ví dụ //*[local-name()='path']."
        )
    for call in _CALL.finditer(bare):
        name = call.group(1)
        if name not in FUNCTIONS and name not in _NOT_FUNCTIONS:
            raise XPathValueError(
                f"Hàm {name}() không có trong XPath 1.0 nên trình duyệt không chạy được. "
                "Dùng các hàm như contains(), starts-with(), translate(), normalize-space()."
            )
    return value
