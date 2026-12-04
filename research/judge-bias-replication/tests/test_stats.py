from jbr.stats import binom_two_sided, mcnemar_exact, wilson


def test_wilson_known_values():
    lo, hi = wilson(76, 88)          # jury-vs-single reports 78-92%
    assert round(lo * 100) == 78 and round(hi * 100) == 92
    lo, hi = wilson(0, 12)
    assert lo == 0 and 0.24 < hi < 0.25
    assert wilson(0, 0) == (None, None)


def test_binomial_and_mcnemar():
    assert binom_two_sided(0, 0) == 1.0
    assert abs(binom_two_sided(0, 5) - 0.0625) < 1e-12
    assert abs(binom_two_sided(1, 4) - 0.625) < 1e-12      # jury-vs-single: 3 vs 1 discordant -> p = 0.63
    assert mcnemar_exact(3, 1) == mcnemar_exact(1, 3)
    assert mcnemar_exact(0, 0) == 1.0
    assert abs(mcnemar_exact(0, 6) - 0.03125) < 1e-12
