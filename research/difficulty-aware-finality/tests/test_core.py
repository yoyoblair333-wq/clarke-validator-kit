"""Core arithmetic: exact binomial, the fixed-sequence rule, the scores, and the guarantee on i.i.d. data."""
import random
from fractions import Fraction

import pytest
from scipy import stats

from dfin import core

S = core.S


@pytest.mark.parametrize("m,k,a", [(0, 0, 50_000), (10, 0, 50_000), (45, 0, 50_000), (77, 1, 50_000), (200, 9, 50_000),
                                   (60, 60, 100_000), (150, 30, 200_000)])
def test_binomial_exact(m, k, a):
    exact = Fraction(core.binom_le_num(m, k, a, S), S ** m)
    assert abs(float(exact) - stats.binom.cdf(k, m, a / S)) < 1e-12
    assert core.pvalue_ppm(m, k, a) == int(exact * S)


def test_min_sizes_are_tight():
    for a, z, m in ((50_000, 0, 45), (50_000, 1, 77), (100_000, 0, 22)):
        assert core.passes(m, z, a, 100_000) and not core.passes(m - 1, z, a, 100_000)


def test_scores():
    assert core.score_m1(5, 0, 3, 0, 0, 0) == 0
    assert core.score_m1(5, 0, 0, 0, 0, 0) == core.R_MISSING
    assert core.score_m1(3, 2, 2, 2, 1, 1) == S
    assert core.score_b1(4, 1) == 400_000
    with pytest.raises(ValueError):
        core.score_m1(0, 0, 0, 0, 0, 0)
    with pytest.raises(ValueError):
        core.rerun_ppm(2, 3)


def test_fixed_sequence_stops_at_first_failure():
    cal = [(0, 0)] * 60 + [(100_000, 1)] * 5 + [(200_000, 0)] * 100
    thr, trace = core.ltt_threshold(cal, 50_000, 100_000, core.GRID)
    assert thr == 50_000 and trace[-1][4] == 0 and len(trace) == 3   # 0 and 50000 pass, 100000 fails, walk stops


def test_no_pass_gives_minus_one():
    thr, trace = core.ltt_threshold([(0, 0)] * 10, 50_000, 100_000, core.GRID)
    assert thr == -1 and len(trace) == 1
    assert core.decide(0, thr) == 0


def test_guarantee_holds_on_iid_data():
    """Simulated exchangeable rounds with a known risk curve: P(true selective risk at chosen threshold > alpha)
    must stay <= delta (Learn-then-Test, fixed sequence)."""
    rng = random.Random(7)
    grid = core.GRID
    # score in grid units 0..20; P(err | score bucket b) = 0.01 + 0.04*b ; bucket probs uniform-ish
    w = [1.0 / 21] * 21
    perr = [min(0.95, 0.01 + 0.04 * b) for b in range(21)]
    true_risk = []
    for b in range(21):
        num = sum(w[i] * perr[i] for i in range(b + 1))
        den = sum(w[i] for i in range(b + 1))
        true_risk.append(num / den)
    bad = 0
    reps = 400
    for _ in range(reps):
        cal = []
        for _ in range(400):
            b = rng.randrange(21)
            cal.append((grid[b], 1 if rng.random() < perr[b] else 0))
        thr, _ = core.ltt_threshold(cal, 100_000, 100_000, grid)
        if thr >= 0 and true_risk[grid.index(thr)] > 0.10:
            bad += 1
    assert bad / reps <= 0.10 + 3 * (0.1 * 0.9 / reps) ** 0.5
