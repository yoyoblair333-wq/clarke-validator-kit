"""Part 2: the security-budget search."""
import csv
import json

import numpy as np
import pytest

from jury import corrupt
from jury.inputs import HERE, stake_snapshot
from jury.sampling import majority


@pytest.fixture(scope="module")
def b():
    _ids, st = stake_snapshot()
    return corrupt.Budget(st)


def test_reproduces_committee_capture_first_point(b):
    # research/committee-capture: a 1% chance needs 546,000 GEN in 13 validators (5.5% of stake)
    r = b.cheapest(5, 0.01)
    assert r["identities"] == 13 and abs(r["stake_GEN"] - 546_000) < 1
    assert abs(r["share_of_total_stake"] - 0.0550) < 5e-4


def test_cheapest_is_cheapest_and_meets_target(b):
    r = b.cheapest(7, 0.10)
    assert r["p_exact"] >= 0.10 - 1e-9
    k = r["identities"]
    # one fewer minimum-stake identity misses the target
    assert b.p(k - 1, b.min_stake, 7) < 0.10 or r["stake_per_identity"] > b.min_stake
    # any other split of the same total does no better
    for kk in (k - 3, k - 1, k + 1):
        s = r["stake_GEN"] / kk
        if s >= b.min_stake:
            assert b.p(kk, s, 7) <= r["p_exact"] + 1e-9


def test_budget_grows_with_target_and_leader_costs_more(b):
    a = [b.cheapest(5, p)["share_of_total_stake"] for p in (0.01, 0.1, 0.5)]
    assert a[0] < a[1] < a[2]
    assert b.cheapest(5, 0.1, leader=True)["stake_GEN"] > b.cheapest(5, 0.1)["stake_GEN"]


def test_linear_weight_counterfactual_needs_more(b):
    _ids, st = stake_snapshot()
    lin = corrupt.Budget(st, beta=1.0)
    assert lin.cheapest(5, 0.01)["share_of_total_stake"] > b.cheapest(5, 0.01)["share_of_total_stake"]


def test_ladder_survival_is_non_increasing(b):
    s = corrupt.ladder_survival(b, 99, 42_000, [5, 7, 11], np.random.default_rng(1), 20_000)
    assert s[0] >= s[1] >= s[2]


def test_saved_budget_rows_are_consistent():
    rows = list(csv.DictReader(open(HERE / "data" / "budget_ladder.csv")))
    assert len(rows) == 27
    inside = sum(r["exact_inside_mc_95ci"] == "True" for r in rows)
    assert inside >= 23        # 27 independent 95% checks: expect about 25.7
    for r in rows:
        assert float(r["p_exact"]) >= float(r["target_p"]) - 1e-6
        assert int(r["identities"]) >= majority(int(r["committee"]))
    s = json.load(open(HERE / "data" / "summary.json"))
    assert s["stake_table"]["validators"] == 48
