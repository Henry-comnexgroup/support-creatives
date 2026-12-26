"""__main__: selfcheck trên Linux không có màn hình X báo cách chạy thay vì để Chrome đổ lỗi."""

from __future__ import annotations

import pytest

from tool_muse import __main__ as cli


def test_selfcheck_without_display_on_linux_says_to_use_xvfb_run(monkeypatch, capsys) -> None:
    monkeypatch.setattr(cli.sys, "platform", "linux")
    monkeypatch.delenv("DISPLAY", raising=False)
    assert cli.needs_display() is True
    assert cli.selfcheck() == 2
    assert "xvfb-run -a python -m tool_muse selfcheck" in capsys.readouterr().err


@pytest.mark.parametrize(("platform", "display"), [("linux", ":99"), ("win32", None)])
def test_a_display_or_a_non_linux_host_needs_nothing_more(monkeypatch, platform, display) -> None:
    monkeypatch.setattr(cli.sys, "platform", platform)
    if display is None:
        monkeypatch.delenv("DISPLAY", raising=False)
    else:
        monkeypatch.setenv("DISPLAY", display)
    assert cli.needs_display() is False


def test_an_unknown_command_prints_the_usage(capsys) -> None:
    assert cli.main(["nope"]) == 2
    assert cli.USAGE in capsys.readouterr().err


# ------------------------------------------------------------------ antidetect-audit F4: fpcheck
def test_fpcheck_needs_an_account(capsys) -> None:
    assert cli.main(["fpcheck"]) == 2
    assert "--account" in capsys.readouterr().err


def test_fpcheck_of_an_unknown_account_says_so(capsys) -> None:
    assert cli.main(["fpcheck", "--account", "gmail-404"]) == 1
    assert "gmail-404" in capsys.readouterr().err


def test_the_fpcheck_report_hashes_the_canvas_and_keeps_what_a_page_reads() -> None:
    from tool_muse import fpcheck

    report = fpcheck.report(
        {
            "canvas": ["data:a", "data:a"],
            "navigator": {"userAgent": "Mozilla/5.0 Chrome/159", "webdriver": False, "languages": ["en-US", "en"]},
            "timezone": "America/Chicago",
        }
    )
    assert report["canvas_stable"] is True and "data:a" not in str(report)
    assert report["timezone"] == "America/Chicago"
    assert report["headless_user_agent"] is False
