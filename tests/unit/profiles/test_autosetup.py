"""D34: which proxies new profiles get (pure: no database)."""

from collections import Counter

from app.modules.profiles.autosetup import Candidate, pick_proxies, rank


def test_unused_proxies_come_first() -> None:
    candidates = [Candidate(1, users=2), Candidate(2, users=0), Candidate(3, users=1)]
    assert pick_proxies(candidates, 1) == [2]
    assert [c.proxy_id for c in rank(candidates)] == [2, 3, 1]


def test_ties_go_to_the_faster_then_the_older_proxy() -> None:
    candidates = [
        Candidate(5, users=0, latency_ms=300),
        Candidate(4, users=0, latency_ms=None),
        Candidate(3, users=0, latency_ms=120),
        Candidate(2, users=0, latency_ms=120),
    ]
    assert [c.proxy_id for c in rank(candidates)] == [2, 3, 5, 4]


def test_vietnamese_proxies_are_never_picked() -> None:
    candidates = [Candidate(1, users=0, country_code="VN"), Candidate(2, users=9)]
    assert pick_proxies(candidates, 2) == [2, 2]
    assert pick_proxies([Candidate(1, users=0, country_code="vn")], 1) == [None]


def test_a_batch_is_spread_over_the_live_proxies() -> None:
    picked = pick_proxies([Candidate(1, users=0), Candidate(2, users=0)], 5)
    assert Counter(picked) == {1: 3, 2: 2}


def test_a_batch_fills_the_least_used_proxy_first() -> None:
    picked = pick_proxies([Candidate(1, users=3), Candidate(2, users=0)], 4)
    assert picked == [2, 2, 2, 1]  # proxy 2 catches up with proxy 1, then they share


def test_no_candidate_means_no_proxy() -> None:
    assert pick_proxies([], 3) == [None, None, None]
    assert pick_proxies([Candidate(1, users=0)], 0) == []
