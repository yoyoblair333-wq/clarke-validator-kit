import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from settlement.survival import clopper_pearson, kaplan_meier, survival_at, upper_bound  # noqa: E402


def test_rule_of_three():
    n = 4938
    assert upper_bound(0, n) == pytest.approx(1 - 0.05 ** (1 / n), rel=1e-9)
    assert upper_bound(0, n) == pytest.approx(3 / n, rel=0.01)


def test_clopper_pearson_known_value():
    lo, hi = clopper_pearson(1, 10)
    assert lo == pytest.approx(0.00253, abs=1e-4)
    assert hi == pytest.approx(0.44502, abs=1e-4)


def test_bounds_reject_bad_input():
    with pytest.raises(ValueError):
        upper_bound(1, 0)
    with pytest.raises(ValueError):
        clopper_pearson(5, 3)


def test_km_textbook():
    # 6 subjects: events at 1, 2, 2; censored at 1.5 and 3; one followed beyond.
    steps = kaplan_meier([1, 2, 2], 6, censor_times=[1.5, 3])
    assert [s.at_risk for s in steps] == [6, 4]
    assert steps[0].s == pytest.approx(5 / 6)
    assert steps[1].s == pytest.approx(5 / 6 * 2 / 4)
    assert survival_at(steps, 1.9)[0] == pytest.approx(5 / 6)
    assert survival_at(steps, 0.5)[0] == 1.0


def test_km_without_censoring_equals_empirical():
    times = [3, 5, 5, 9]
    steps = kaplan_meier(times, 100)
    assert steps[-1].s == pytest.approx(96 / 100)
    for st in steps:
        assert st.lo <= st.s <= st.hi


def test_km_interval_inside_unit():
    steps = kaplan_meier([1] * 50, 60)
    assert 0 <= steps[0].lo <= steps[0].s <= steps[0].hi <= 1
    assert not math.isnan(steps[0].lo)
