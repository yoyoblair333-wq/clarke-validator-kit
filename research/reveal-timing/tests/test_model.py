from itertools import product

import pytest

from reveal.model import (has_majority, pivot_from_disagree_counts, pivot_upper_bound_rounds,
                          pivotal_share_brute, pivotal_share_of_seats, reroll_probability)


@pytest.mark.parametrize("votes", [list(v) for v in product("ADT", repeat=5)][::7])
def test_pivotal_share_matches_enumeration_of_reveal_orders(votes):
    assert pivotal_share_of_seats(votes) == pytest.approx(pivotal_share_brute(votes))


def test_unanimous_and_lopsided_rounds_are_never_pivotal():
    assert pivotal_share_of_seats(list("AAAAA")) == 0
    assert pivotal_share_of_seats(list("AAAAD")) == 0
    assert pivotal_share_of_seats(list("AAADD")) == pytest.approx(3 / 5)


def test_timeout_replacing_agree_never_reduces_pivotality():
    """Justifies the lower bound: counting every non-disagree seat as agree can only undercount."""
    for votes in product("ADT", repeat=5):
        if "T" not in votes:
            continue
        as_agree = ["A" if v == "T" else v for v in votes]
        assert pivotal_share_of_seats(list(votes)) >= pivotal_share_of_seats(as_agree) - 1e-12


def test_pivotal_needs_two_non_agree_seats():
    """Justifies the upper bound's necessary condition."""
    for votes in product("ADT", repeat=5):
        if pivotal_share_of_seats(list(votes)) > 0:
            assert sum(v != "A" for v in votes) >= 2


def test_bradbury_bounds_reproduce():
    dk = [4833, 50, 26, 17, 7, 12]
    tk = [4731, 168, 34, 11, 1, 0]
    assert pivot_from_disagree_counts(dk) == pytest.approx(25.8)
    assert pivot_upper_bound_rounds(dk, tk, 17) == 125


def test_majority_threshold():
    assert has_majority(list("AAA"), 5) and not has_majority(list("AA"), 5)
    assert has_majority(list("DDDD"), 7) and not has_majority(list("DDD"), 7)


def test_reroll():
    assert reroll_probability(0.1, 0) == pytest.approx(0.1)
    assert reroll_probability(0.1, 1) == pytest.approx(0.19)
    assert reroll_probability(0.01, 3) == pytest.approx(1 - 0.99 ** 4)
