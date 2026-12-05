"""The standard-library statistics agree with scipy."""
import math

import pytest
from scipy import stats as ss

from bflip.stats import auroc, fisher_greater, mcnemar_exact, newcombe_diff, wilson


@pytest.mark.parametrize("t", [(12, 5, 6, 28), (0, 17, 0, 34), (17, 0, 3, 31), (5, 5, 5, 5)])
def test_fisher_matches_scipy(t):
    a, b, c, d = t
    assert math.isclose(fisher_greater(a, b, c, d), ss.fisher_exact([[a, b], [c, d]], alternative="greater")[1], rel_tol=1e-9)


@pytest.mark.parametrize("b,c", [(0, 0), (3, 1), (7, 0), (4, 4)])
def test_mcnemar_matches_binomtest(b, c):
    want = 1.0 if b + c == 0 else ss.binomtest(min(b, c), b + c, 0.5).pvalue
    assert math.isclose(mcnemar_exact(b, c), want, rel_tol=1e-9)


@pytest.mark.parametrize("k,n", [(76, 88), (0, 10), (10, 17), (1, 34)])
def test_wilson_matches_statsmodels(k, n):
    from statsmodels.stats.proportion import proportion_confint
    lo, hi = proportion_confint(k, n, method="wilson")
    w = wilson(k, n)
    assert math.isclose(w[0], lo, abs_tol=1e-12) and math.isclose(w[1], hi, abs_tol=1e-12)


def test_newcombe_contains_point():
    lo, hi = newcombe_diff(12, 17, 4, 34)
    assert lo < 12 / 17 - 4 / 34 < hi


def test_auroc_matches_mannwhitney():
    s = [0.1, 0.4, 0.4, 0.9, 0.2, 0.7, 0.7, 0.3]
    y = [0, 1, 0, 1, 0, 1, 0, 0]
    u = ss.mannwhitneyu([a for a, b in zip(s, y) if b], [a for a, b in zip(s, y) if not b]).statistic
    assert math.isclose(auroc(s, y), u / (3 * 5))
