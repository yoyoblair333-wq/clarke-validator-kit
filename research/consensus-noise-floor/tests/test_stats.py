import random

from nf.stats import PairTable, bootstrap, pct, wilson


def test_wilson_known_values():
    lo, hi = wilson(0, 10)
    assert lo == 0 and abs(hi - 0.2775) < 1e-3
    lo, hi = wilson(5, 10)
    assert abs(lo - 0.2366) < 1e-3 and abs(hi - 0.7634) < 1e-3
    assert wilson(0, 0) == [None, None]


def test_pct_interpolates():
    assert pct([1, 2, 3, 4], 0.5) == 2.5
    assert pct([None, 1], 0.5) == 1


def test_pair_table_weights_and_rate():
    g = {"P": ["a", "b"]}
    t = PairTable(g)
    t.add("P", "a", "a", True)      # pair inside transaction a
    t.add("P", "a", "b", False)     # pair across a and b
    assert t.rate() == 0.5
    # a drawn twice, b once: inside-a weight 2, across weight 2*1
    assert t.rate({"P": [2, 1]}) == 2 / 4
    # b not drawn: only the inside-a pair remains
    assert t.rate({"P": [2, 0]}) == 1.0


def test_bootstrap_degenerate_and_seeded():
    g = {"P": ["a", "b", "c"]}
    t = PairTable(g)
    for x in "abc":
        t.add("P", x, x, True)
    assert bootstrap([t], lambda r: r, reps=200) == [1.0, 1.0]
    t2 = PairTable(g)
    for i, x in enumerate("abc"):
        t2.add("P", x, x, i == 0)
    a = bootstrap([t2], lambda r: r, reps=300, seed=1)
    b = bootstrap([t2], lambda r: r, reps=300, seed=1)
    assert a == b and a[0] <= 1 / 3 <= a[1]
