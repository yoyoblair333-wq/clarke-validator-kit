"""Offline tests of the protocol model: binomial identities, brute-force enumeration, limits."""
import itertools
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from odsec import model as M  # noqa: E402


def brute_round(n, w, rotations):
    """Enumerate every wrong/right pattern of n seats and every leader order (exact)."""
    aw = ar = 0.0
    for pat in itertools.product((0, 1), repeat=n):
        pp = 1.0
        for x in pat:
            pp *= w if x else (1 - w)
        j = sum(pat)
        orders = list(itertools.permutations(range(n), min(rotations + 1, n)))
        for o in orders:
            for lead in o:
                agree = sum(1 for x in pat if x == pat[lead])
                if agree * 2 > n:
                    if pat[lead]:
                        aw += pp / len(orders)
                    else:
                        ar += pp / len(orders)
                    break
    return aw, ar


@pytest.mark.parametrize("n,w,r", [(5, 0.2, 0), (5, 0.35, 2), (4, 0.3, 1), (3, 0.5, 2)])
def test_round_dist_matches_enumeration(n, w, r):
    aw, ar, und = M.round_dist(n, w, r)
    bw, br = brute_round(n, w, r)
    assert aw == pytest.approx(bw, abs=1e-12)
    assert ar == pytest.approx(br, abs=1e-12)
    assert aw + ar + und == pytest.approx(1.0)


def test_tail_identity():
    assert M.tail(5, 3, 0.5) == pytest.approx(0.5)
    assert M.tail(7, 4, 0.2) == pytest.approx(sum(M._C[7][j] * 0.2 ** j * 0.8 ** (7 - j) for j in range(4, 8)))
    assert M.tail(5, 0, 0.3) == 1.0 and M.tail(5, 6, 0.3) == 0.0


def test_no_appeal_equals_round():
    w = 0.17
    aw, ar, und = M.round_dist(5, w, 2)
    fw, fr, fu = M.exact_final(w, appeals=0, rotations=2)
    assert (fw, fr, fu) == pytest.approx((aw, ar, und))


def test_one_appeal_by_hand():
    w = 0.2
    aw, ar, und = M.round_dist(5, w, 2)
    ps = M.appeal_success(7, w, True)
    bw, br, bu = M.round_dist(11, w, 2)
    expect_wrong = aw * ((1 - ps) + ps * bw)
    fw, fr, fu = M.exact_final(w, appeals=1, rotations=2)
    assert fw == pytest.approx(expect_wrong)
    assert fw + fr + fu == pytest.approx(1.0)


def test_appeals_monotone_under_independence():
    vals = [M.exact_final(0.15, appeals=k)[0] for k in range(4)]
    assert all(a >= b - 1e-15 for a, b in zip(vals, vals[1:]))
    assert vals[0] / vals[2] > 10


def test_rho_zero_is_independence():
    a = M.exact_integrated(0.2, 0.0, appeals=2)["final_wrong"]
    b = M.exact_final(0.2, appeals=2)[0]
    assert a == pytest.approx(b)


def test_correlation_weakens_appeals():
    ind = M.exact_integrated(0.2, 0.0, appeals=2)["final_wrong"]
    cor = M.exact_integrated(0.2, 0.5, appeals=2, nodes=200)["final_wrong"]
    assert cor > 20 * ind


def test_beta_nodes_mean():
    xs, ws = M.beta_nodes(0.2, 0.3, 400)
    assert float((xs * ws).sum()) == pytest.approx(0.2, abs=2e-3)


def test_dishonest_seats_push_wrong():
    a = M.exact_integrated(0.1, 0.0, dishonest=0.0, appeals=1)["final_wrong"]
    b = M.exact_integrated(0.1, 0.0, dishonest=0.2, appeals=1)["final_wrong"]
    assert b > a


def test_condorcet_flip():
    # 3 of 5 beats one judge only while each judge is right more often than not
    assert M.tail(5, 3, 0.3) < 0.3
    assert M.tail(5, 3, 0.6) > 0.6


def test_random_vote_round():
    acc, und, att = M.random_vote_round(5, 0.5, rotations=2)
    assert und == pytest.approx(0.125)
    assert acc == pytest.approx(0.875)
    assert att == pytest.approx(1 + 0.5 + 0.25)


def test_mc_matches_exact_under_independence():
    import math
    fams = ["a", "b", "c", "d"] * 50
    flat = M.FamilyModel({f: math.log(0.2 / 0.8) for f in "abcd"}, 0.0, 0.0)
    r = M.simulate(flat, fams, items=6000, appeals=0, rotations=2, seed=7)
    exact = M.exact_final(0.2, appeals=0, rotations=2)[0]
    assert r["final_wrong"] == pytest.approx(exact, abs=0.012)


def test_mc_family_copy_correlates():
    fams = ["a"] * 10 + ["b"] * 10
    m = M.FamilyModel({"a": -1.0, "b": -1.0}, 0.0, 1.0)
    r = M.simulate(m, fams, items=3000, appeals=0, rotations=0, seed=3)
    # with two families copying their answer, a 5-seat majority is wrong about as often as a family
    assert r["final_wrong"] > 0.2


def test_mc_short_committee_on_small_pool():
    fams = ["a"] * 12
    m = M.FamilyModel({"a": 0.0}, 0.0, 0.0)
    r = M.simulate(m, fams, items=500, appeals=2, ladder="docs_current", seed=5)
    assert r["short_committees"] > 0
