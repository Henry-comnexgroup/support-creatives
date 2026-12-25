from datetime import UTC, datetime, timedelta

import pytest

from app.modules.chat.timeline import list_time, preview, separator_label

# 25/12/2026 09:21 in Vietnam (UTC+7)
NOW = datetime(2026, 12, 25, 2, 21, tzinfo=UTC)


def at(hours_ago: float) -> datetime:
    return NOW - timedelta(hours=hours_ago)


def test_the_first_message_gets_a_time_mark() -> None:
    assert separator_label(None, NOW, NOW) == "09:21"


def test_a_mark_only_after_fifteen_minutes() -> None:
    previous = NOW - timedelta(minutes=15)

    assert separator_label(previous + timedelta(seconds=1), NOW, NOW) is None
    assert separator_label(previous, NOW, NOW) == "09:21"


@pytest.mark.parametrize(
    ("when", "label"),
    [
        (datetime(2026, 12, 24, 23, 30, tzinfo=UTC), "06:30"),  # 25/12 06:30 local: today
        (datetime(2026, 12, 24, 16, 59, tzinfo=UTC), "Hôm qua 23:59"),
        (datetime(2026, 12, 23, 2, 0, tzinfo=UTC), "23/12/2026 09:00"),
        (datetime(2025, 1, 2, 3, 4, tzinfo=UTC), "02/01/2025 10:04"),
    ],
)
def test_marks_say_today_yesterday_or_the_date_in_vietnam_time(when: datetime, label: str) -> None:
    assert separator_label(None, when, NOW) == label


@pytest.mark.parametrize(
    ("when", "label"),
    [
        (None, ""),
        (at(1), "08:21"),
        (datetime(2026, 12, 24, 10, 0, tzinfo=UTC), "Hôm qua"),
        (datetime(2026, 3, 1, 10, 0, tzinfo=UTC), "01/03"),
        (datetime(2025, 12, 31, 10, 0, tzinfo=UTC), "31/12/2025"),
    ],
)
def test_the_conversation_list_time(when: datetime | None, label: str) -> None:
    assert list_time(when, NOW) == label


@pytest.mark.parametrize(
    ("body", "kinds", "expected"),
    [
        ("hello muse", [], "hello muse"),
        ("  dòng một\n\n  dòng hai  ", [], "dòng một dòng hai"),
        ("x" * 130, [], "x" * 119 + "…"),
        ("", ["image", "image", "video"], "[2 ảnh, 1 video]"),
        ("", ["image"], "[1 ảnh]"),
        ("", ["video", "video"], "[2 video]"),
        ("xem lại nhé", ["image"], "xem lại nhé"),
        ("", [], ""),
    ],
)
def test_the_preview_of_the_last_message(body: str, kinds: list[str], expected: str) -> None:
    assert preview(body, kinds) == expected
