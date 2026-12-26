import json
from pathlib import Path
from typing import Any

import pytest

from app.modules.profiles import fingerprint
from app.modules.profiles.fingerprint import Summary

SAMPLE: dict[str, Any] = json.loads(
    (Path(__file__).parents[2] / "fixtures" / "profiles" / "fingerprint-windows.json").read_text(
        encoding="utf-8"
    )
)


def test_pack_then_unpack_gives_the_same_dict() -> None:
    packed = fingerprint.pack(SAMPLE)

    assert isinstance(packed, bytes)
    assert fingerprint.unpack(packed) == SAMPLE


def test_packing_is_smaller_than_the_json() -> None:
    raw = json.dumps(SAMPLE).encode()

    assert len(fingerprint.pack(SAMPLE)) < len(raw)


def test_non_ascii_text_survives_packing() -> None:
    odd = {"navigator": {"userAgent": "Mozilla Việt Nam ✓"}}

    assert fingerprint.unpack(fingerprint.pack(odd)) == odd


def test_summary_of_the_sample() -> None:
    assert fingerprint.summarize(SAMPLE) == Summary(
        user_agent=SAMPLE["navigator"]["userAgent"],
        platform="Win32",
        screen_width=1920,
        screen_height=1080,
        cpu_cores=SAMPLE["navigator"]["hardwareConcurrency"],
        gpu_renderer=SAMPLE["gpu"]["renderer"],
    )
    assert "Windows NT 10.0" in fingerprint.summarize(SAMPLE).user_agent


def test_the_gpu_falls_back_to_the_unmasked_renderer() -> None:
    without = {k: v for k, v in SAMPLE.items() if k != "gpu"}

    assert fingerprint.summarize(without).gpu_renderer == SAMPLE["gpuInfo"]["unmaskedRenderer"]


@pytest.mark.parametrize("empty", [{}, {"navigator": None, "screen": "x", "gpu": []}])
def test_a_summary_never_fails_on_missing_or_odd_data(empty: dict[str, Any]) -> None:
    assert fingerprint.summarize(empty) == Summary("", "", None, None, None, "")


def test_numbers_that_arrive_as_text_or_junk() -> None:
    odd = {
        "navigator": {"hardwareConcurrency": "8", "platform": 5},
        "screen": {"width": "1920", "height": True},
    }

    summary = fingerprint.summarize(odd)

    assert (summary.cpu_cores, summary.screen_width, summary.screen_height) == (8, 1920, None)
    assert summary.platform == ""


def test_long_text_is_cut_to_what_the_columns_hold() -> None:
    long = {"navigator": {"userAgent": "u" * 900}, "gpu": {"renderer": "g" * 900}}

    summary = fingerprint.summarize(long)

    assert len(summary.user_agent) == 500 and len(summary.gpu_renderer) == 300


def test_generate_uses_the_generator_it_is_given() -> None:
    seen: list[str] = []

    def fake(os: str) -> dict[str, Any]:
        seen.append(os)
        return {"os": os}

    assert fingerprint.generate("macos", fake) == {"os": "macos"}
    assert seen == ["macos"]


def test_generate_refuses_an_unknown_system() -> None:
    with pytest.raises(ValueError, match="amiga"):
        fingerprint.generate("amiga", lambda os: {})


@pytest.mark.parametrize(("os", "marker"), [("windows", "Windows NT"), ("macos", "Macintosh")])
def test_the_real_generator_keeps_to_the_screen_limit_and_the_chosen_system(
    os: str, marker: str
) -> None:
    fp = fingerprint.generate(os)
    summary = fingerprint.summarize(fp)

    assert marker in summary.user_agent
    assert summary.screen_width is not None and summary.screen_height is not None
    assert summary.screen_width <= fingerprint.MAX_WIDTH
    assert summary.screen_height <= fingerprint.MAX_HEIGHT
    assert fingerprint.unpack(fingerprint.pack(fp)) == fp
    assert len(fingerprint.pack(fp)) < 60_000
