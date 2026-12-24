import json

import pytest
from fastapi import Response

from app.web.toast import Toast, decode, encode, hx_toast

KEY = "k" * 48


def test_round_trip_keeps_vietnamese_message() -> None:
    toast = Toast("Đã thêm proxy.", "success")

    assert decode(encode(toast, KEY), KEY) == toast


@pytest.mark.parametrize(
    "mutate",
    [
        lambda v: v[:-1] + ("0" if v[-1] != "0" else "1"),  # signature changed
        lambda v: "x" + v,  # payload changed
        lambda v: v.split(".")[0],  # signature removed
        lambda v: "",  # empty
    ],
)
def test_tampered_values_are_ignored(mutate) -> None:  # type: ignore[no-untyped-def]
    assert decode(mutate(encode(Toast("Đã lưu."), KEY)), KEY) is None


def test_value_signed_with_another_key_is_ignored() -> None:
    assert decode(encode(Toast("Đã lưu."), KEY), "z" * 48) is None


def test_unknown_tone_is_rejected() -> None:
    with pytest.raises(ValueError, match="tone"):
        Toast("x", "purple")


def test_hx_toast_sets_an_ascii_hx_trigger_header() -> None:
    response = hx_toast(Response(), "Đã xóa profile.", "info", extra={"sc:panel-close": True})

    header = response.headers["HX-Trigger"]
    assert header.isascii()
    assert json.loads(header) == {
        "sc:toast": {"message": "Đã xóa profile.", "tone": "info"},
        "sc:panel-close": True,
    }
