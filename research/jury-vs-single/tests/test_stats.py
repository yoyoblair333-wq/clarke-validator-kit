import math

import pytest

from jury.stats import majority, mcnemar_exact, paired_bootstrap_diff, wilson


def test_wilson_reference_values():
    lo, hi = wilson(18, 24)                       # equivalence-benchmark reports 75% [55-88]
    assert round(lo * 100) == 55 and round(hi * 100) == 88
    lo, hi = wilson(24, 24)
    assert round(lo * 100) == 86 and hi == 1.0
    assert wilson(0, 0) == (0.0, 1.0)
    lo, hi = wilson(0, 10)
    assert lo == 0.0 and 0.27 < hi < 0.28


@pytest.mark.parametrize("b,c,p", [(0, 6, 0.03125), (6, 0, 0.03125), (3, 3, 1.0), (0, 0, 1.0),
                                   (1, 9, 2 * (1 + 10) / 1024)])
def test_mcnemar_exact(b, c, p):
    assert math.isclose(mcnemar_exact(b, c), p)


def test_bootstrap_is_deterministic_and_brackets_the_estimate():
    a = [1] * 20 + [0] * 5
    b = [1] * 15 + [0] * 10
    d1 = paired_bootstrap_diff(a, b, reps=2000)
    d2 = paired_bootstrap_diff(a, b, reps=2000)
    assert d1 == d2
    assert math.isclose(d1[0], 0.2) and d1[1] <= 0.2 <= d1[2]
    assert paired_bootstrap_diff([1, 1], [1, 1], reps=200) == (0.0, 0.0, 0.0)


def test_majority():
    assert majority(["yes", "yes", "no"]) == "yes"
    assert majority(["no", "invalid", "no", "yes"]) == "no"
    assert majority(["yes", "no"]) is None
    assert majority([]) is None
