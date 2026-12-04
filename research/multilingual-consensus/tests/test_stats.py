from mlc.stats import fisher_two_sided, mcnemar_exact, wilson, min_detectable


def test_fisher_known_values():
    assert abs(fisher_two_sided(3, 1, 1, 3) - 0.4857) < 1e-4          # Fisher's tea-tasting table
    assert abs(fisher_two_sided(10, 0, 5, 5) - 0.0325) < 1e-4
    assert fisher_two_sided(10, 0, 10, 0) == 1.0


def test_mcnemar_exact():
    assert mcnemar_exact(0, 0) == 1.0
    assert abs(mcnemar_exact(5, 0) - 0.0625) < 1e-9
    assert abs(mcnemar_exact(6, 0) - 0.03125) < 1e-9


def test_wilson_bounds():
    lo, hi = wilson(10, 10)
    assert hi == 1.0 and 0.69 < lo < 0.73
    assert wilson(0, 0) == (None, None)


def test_min_detectable_on_ten_cases():
    # 10/10 against k/10 is significant only once k <= 5: this sample cannot see small drops
    assert min_detectable(10) == 5
