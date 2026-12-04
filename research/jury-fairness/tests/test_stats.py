import numpy as np
from scipy.stats import binom

from jury.stats import bh, g_stat, holm, mc_p, sum_of_binomials_pmf, two_sided_p


def test_holm_and_bh_known_values():
    p = np.array([0.01, 0.04, 0.03, 0.005])
    assert np.allclose(holm(p), [0.03, 0.06, 0.06, 0.02])
    assert np.allclose(bh(p), [0.02, 0.04, 0.04, 0.02])


def test_sum_of_binomials_is_a_distribution_and_matches_single_binomial():
    pmf = sum_of_binomials_pmf([10, 20, 5], [0.1, 0.3, 0.5])
    assert abs(pmf.sum() - 1) < 1e-12
    assert abs((np.arange(len(pmf)) * pmf).sum() - (1 + 6 + 2.5)) < 1e-10
    assert np.allclose(sum_of_binomials_pmf([30], [0.2]), binom.pmf(np.arange(31), 30, 0.2))


def test_two_sided_p_bounds():
    pmf = binom.pmf(np.arange(101), 100, 0.5)
    assert two_sided_p(pmf, 50) == 1.0
    assert two_sided_p(pmf, 30) < 1e-4


def test_g_zero_when_observed_equals_expected_and_mc_p_floor():
    assert abs(g_stat([5, 10], [5, 10])) < 1e-12
    assert mc_p(10.0, np.zeros(99)) == 0.01
