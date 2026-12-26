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


# ----- antidetect-audit T9: at most N Gmail per proxy, other /24 first -----


def test_a_full_proxy_is_never_picked_and_none_is_left_when_all_are_full() -> None:
    candidates = [Candidate(1, users=2), Candidate(2, users=1)]

    assert pick_proxies(candidates, 3, cap=2) == [2, None, None]
    assert pick_proxies([Candidate(1, users=5)], 1, cap=2) == [None]


def test_a_batch_stops_at_the_cap() -> None:
    assert pick_proxies([Candidate(1, users=0), Candidate(2, users=0)], 5, cap=2) == [
        1,
        2,
        1,
        2,
        None,
    ]


def test_rank_leaves_out_the_full_proxies() -> None:
    candidates = [Candidate(1, users=2), Candidate(2, users=0), Candidate(3, users=1)]

    assert [c.proxy_id for c in rank(candidates, cap=2)] == [2, 3]
    assert [c.proxy_id for c in rank(candidates)] == [2, 3, 1]  # no cap: as before


def test_a_proxy_whose_24_already_reaches_gmail_comes_after_one_in_a_free_24() -> None:
    crowded_net = Candidate(1, users=0, subnet="203.0.113.0/24", subnet_users=1)
    free_net = Candidate(2, users=0, latency_ms=900, subnet="198.51.100.0/24")

    assert pick_proxies([crowded_net, free_net], 2) == [2, 1]
    assert [c.proxy_id for c in rank([crowded_net, free_net])] == [2, 1]


def test_picking_a_proxy_weighs_on_the_others_of_its_24() -> None:
    first = Candidate(1, users=0, subnet="203.0.113.0/24")
    same_net = Candidate(2, users=0, subnet="203.0.113.0/24")
    other_net = Candidate(3, users=0, subnet="198.51.100.0/24")

    assert pick_proxies([first, same_net, other_net], 3) == [1, 3, 2]


# ----- D40 (N7): with SC_PROXY_EXIT_COUNTRIES set, only proxies of those exit countries -----
# (survey 2026-12-26: three Gmail landed on the one UA proxy among US ones, and all three failed)
US = frozenset({"US"})


def test_only_the_allowed_exit_countries_are_picked() -> None:
    candidates = [
        Candidate(1, users=0, country_code="UA"),
        Candidate(2, users=1, country_code="US"),
    ]

    assert pick_proxies(candidates, 2, cap=2, countries=US) == [2, None]
    assert [c.proxy_id for c in rank(candidates, 2, countries=US)] == [2]


def test_a_proxy_of_unknown_country_is_left_out_once_countries_are_set() -> None:
    assert pick_proxies([Candidate(1, users=0)], 1, countries=US) == [None]
    assert pick_proxies([Candidate(1, users=0, country_code="us")], 1, countries=US) == [1]


def test_no_countries_picks_as_before() -> None:
    candidates = [
        Candidate(1, users=0, country_code="UA"),
        Candidate(2, users=1, country_code="US"),
    ]

    assert pick_proxies(candidates, 2, cap=2, countries=frozenset()) == [1, 1]
    assert pick_proxies(candidates, 2, cap=2) == [1, 1]


def test_vietnamese_proxies_stay_out_even_when_allowed() -> None:
    assert pick_proxies(
        [Candidate(1, users=0, country_code="VN")], 1, countries=frozenset({"VN"})
    ) == [None]
