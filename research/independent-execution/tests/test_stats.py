import math

from iex import stats


def test_wilson_known_value():
    lo, hi = stats.wilson(8, 10)
    assert abs(lo - 0.4902) < 1e-3 and abs(hi - 0.9433) < 1e-3
    assert stats.wilson(0, 0) == (0.0, 1.0)


def test_cp_upper_zero_successes_closed_form():
    for n in (5, 50, 300):
        assert abs(stats.cp_upper(0, n) - (1 - 0.05 ** (1 / n))) < 1e-6
    assert stats.cp_upper(5, 5) == 1.0


def test_binomial_tail_sums_to_one():
    assert abs(sum(stats.binom_pmf(k, 20, 0.3) for k in range(21)) - 1) < 1e-12
    assert abs(stats.binom_sf(0, 20, 0.3) - 1) < 1e-12
    assert stats.binom_sf(21, 20, 0.3) == 0.0


def test_threshold_controls_false_flags():
    for k in (1, 2, 5, 20, 60):
        for p in (0.0, 0.01, 0.05, 0.2):
            t = stats.threshold(k, p, 0.01)
            assert t == k + 1 or stats.binom_sf(t, k, p) <= 0.01
            if t > 1 and t <= k:
                assert stats.binom_sf(t - 1, k, p) > 0.01


def test_threshold_one_seat_needs_tiny_honest_rate():
    assert stats.threshold(1, 0.005, 0.01) == 1
    assert stats.threshold(1, 0.02, 0.01) == 2          # one agree on one canary is not enough


def test_ranksum():
    u, p = stats.ranksum([1, 2, 3], [1, 2, 3])
    assert p > 0.9
    u, p = stats.ranksum(list(range(30)), list(range(100, 130)))
    assert p < 1e-6


def test_quantile():
    assert stats.quantile([1, 2, 3, 4], 0.5) == 2.5
    assert stats.quantile([], 0.5) is None
