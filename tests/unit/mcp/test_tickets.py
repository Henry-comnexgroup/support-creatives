"""Upload and download tickets: signed, short-lived, bound to one user (and one file)."""

import threading
from datetime import UTC, datetime, timedelta

import pytest

from app.modules.mcp import tickets

SECRET = "s" * 48
NOW = datetime(2026, 12, 26, 8, 0, tzinfo=UTC)


def test_an_upload_ticket_reads_back_for_ten_minutes() -> None:
    raw = tickets.issue_upload(SECRET, user_id=7, now=NOW)
    ticket = tickets.read(SECRET, raw, "up", now=NOW + timedelta(minutes=10, seconds=-1))
    assert ticket.user_id == 7
    assert ticket.media_id is None
    assert ticket.expires_at == NOW + timedelta(minutes=10)
    with pytest.raises(tickets.TicketError):
        tickets.read(SECRET, raw, "up", now=NOW + timedelta(minutes=10))


def test_a_download_ticket_names_its_file_and_lasts_fifteen_minutes() -> None:
    raw = tickets.issue_download(SECRET, user_id=7, media_id=42, now=NOW)
    ticket = tickets.read(SECRET, raw, "down", now=NOW + timedelta(minutes=14))
    assert (ticket.user_id, ticket.media_id) == (7, 42)
    with pytest.raises(tickets.TicketError):
        tickets.read(SECRET, raw, "down", now=NOW + timedelta(minutes=15))


def test_tickets_are_url_safe_and_unique() -> None:
    first = tickets.issue_upload(SECRET, user_id=1, now=NOW)
    second = tickets.issue_upload(SECRET, user_id=1, now=NOW)
    assert first != second
    assert set(first) <= set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_.")


@pytest.mark.parametrize(
    "mangle",
    [
        lambda raw: raw[:-1] + ("A" if raw[-1] != "A" else "B"),  # signature changed
        lambda raw: ("B" if raw[0] != "B" else "C") + raw[1:],  # payload changed
        lambda raw: raw.replace(".", ""),  # no separator
        lambda raw: "",
        lambda raw: "abc.def",
    ],
)
def test_a_changed_ticket_is_refused(mangle: object) -> None:
    raw = tickets.issue_download(SECRET, user_id=7, media_id=42, now=NOW)
    with pytest.raises(tickets.TicketError) as error:
        tickets.read(SECRET, mangle(raw), "down", now=NOW)  # type: ignore[operator]
    assert error.value.message == "Link đã hết hạn hoặc không hợp lệ. Hãy xin link mới."


def test_another_key_or_kind_is_refused() -> None:
    raw = tickets.issue_upload(SECRET, user_id=7, now=NOW)
    with pytest.raises(tickets.TicketError):
        tickets.read("t" * 48, raw, "up", now=NOW)
    with pytest.raises(tickets.TicketError):
        tickets.read(SECRET, raw, "down", now=NOW)


def test_the_upload_counter_allows_ten_files_per_ticket() -> None:
    counter = tickets.UploadCounter()
    raw = tickets.issue_upload(SECRET, user_id=7, now=NOW)
    ticket = tickets.read(SECRET, raw, "up", now=NOW)
    assert all(counter.take(ticket, now=NOW) for _ in range(10))
    assert counter.take(ticket, now=NOW) is False
    other = tickets.read(SECRET, tickets.issue_upload(SECRET, user_id=7, now=NOW), "up", now=NOW)
    assert counter.take(other, now=NOW) is True


def test_the_upload_counter_is_safe_across_threads() -> None:
    counter = tickets.UploadCounter()
    ticket = tickets.read(SECRET, tickets.issue_upload(SECRET, user_id=7, now=NOW), "up", now=NOW)
    granted: list[bool] = []

    def take() -> None:
        granted.append(counter.take(ticket, now=NOW))

    threads = [threading.Thread(target=take) for _ in range(40)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert granted.count(True) == 10


def test_the_upload_counter_forgets_expired_tickets() -> None:
    counter = tickets.UploadCounter()
    old = tickets.read(SECRET, tickets.issue_upload(SECRET, user_id=7, now=NOW), "up", now=NOW)
    counter.take(old, now=NOW)
    later = NOW + timedelta(minutes=11)
    raw = tickets.issue_upload(SECRET, user_id=7, now=later)
    fresh = tickets.read(SECRET, raw, "up", now=later)
    counter.take(fresh, now=later)
    assert set(counter.counts) == {fresh.nonce}
