import math
import random

from anchor import stats as S


def test_single_table_matches_hand_calculation():
    st = S.mh([(10, 20, 30, 40)])
    assert math.isclose(st["or_mh"], (10 * 40) / (20 * 30))
    # Woolf variance equals RGB for one table
    assert math.isclose(st["log_var"], 1 / 10 + 1 / 20 + 1 / 30 + 1 / 40, rel_tol=1e-9)


def test_strata_without_both_groups_are_ignored():
    st = S.mh([(5, 5, 0, 0), (0, 0, 3, 3), (2, 8, 4, 6)])
    assert st["strata_used"] == 1


def test_continuity_correction_truncates_at_zero():
    st = S.mh([(1, 1, 1, 1)])
    assert st["p"] == 1.0


def test_holm():
    assert S.holm([0.01, 0.04, 0.03]) == [0.03, 0.06, 0.06]


def test_ratio_test_symmetry():
    a = S.mh([(10, 90, 30, 70), (5, 45, 15, 35)])
    b = S.mh([(20, 80, 25, 75), (10, 40, 12, 38)])
    r1, r2 = S.ratio_test(a, b), S.ratio_test(b, a)
    assert math.isclose(r1["ratio"] * r2["ratio"], 1.0)
    assert math.isclose(r1["p"], r2["p"])


def _planted(OR, seed, strata=60, n1=6, n0=24, p0=0.3):
    rng = random.Random(seed)
    tabs = []
    for _ in range(strata):
        o1 = p0 / (1 - p0) * OR
        p1 = o1 / (1 + o1)
        a = sum(rng.random() < p1 for _ in range(n1))
        c = sum(rng.random() < p0 for _ in range(n0))
        tabs.append((a, n1 - a, c, n0 - c))
    return S.mh(tabs)


def test_planted_effect_is_recovered():
    st = _planted(0.3, 1)
    assert st["ci_high"] < 1 and st["p"] < 0.01


def test_null_effect_covers_one():
    covered = sum(1 for s in range(40) if _planted(1.0, 100 + s)["ci_low"] <= 1 <= _planted(1.0, 100 + s)["ci_high"])
    assert covered >= 34          # ~95% nominal


def test_newcombe_contains_point():
    d, lo, hi = S.newcombe_diff(19, 21, 155, 202)
    assert lo < d < hi
