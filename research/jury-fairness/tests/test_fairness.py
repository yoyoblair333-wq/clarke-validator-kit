"""Part 1: the audit is calibrated (does not cry wolf on data drawn from the model), has
power (flags a validator whose weight is quietly inflated), and the saved results hold."""
import copy
import json

import numpy as np
import pytest

from jury import fairness as F
from jury.inputs import HERE, epoch_data, stable_window


@pytest.fixture(scope="module")
def ed():
    return epoch_data()


def _with_seats(ed, models, seats_by_epoch):
    ed2 = copy.deepcopy(ed)
    for m, s in zip(models, seats_by_epoch):
        j = ed2.epochs.index(m.epoch)
        ed2.seats[m.pool, j] = s
    return ed2


def test_eligibility_rules_mark_the_three_known_partial_epochs(ed):
    models = F.build(ed)
    partial = sum(int((~m.tested).sum()) for m in models)
    assert partial == 3          # two partial epochs around one ban, one around another
    for m in models:
        assert abs(m.pi.sum() - 5) < 1e-9


def test_null_data_are_not_flagged(ed):
    rng = np.random.default_rng(1)
    models = F.build(ed)
    sims = F.simulate_seats(models, rng, 3)
    flagged = 0
    for s in sims:
        res, *_ = F.seat_audit(_with_seats(ed, models, s), np.random.default_rng(2), reps=60)
        flagged += res["flagged_holm_0.05"]
    assert flagged <= 1


def test_inflated_validator_is_flagged(ed):
    rng = np.random.default_rng(3)
    models = F.build(ed)
    target = int(np.argmax([sum(((m.pool == i) & m.tested).any() for m in models) for i in range(len(ed.ids))]))
    biased = copy.deepcopy(models)
    for m in biased:
        loc = np.where(m.pool == target)[0]
        if len(loc):
            m.weight[loc] *= 1.6
    s = F.simulate_seats(biased, rng, 1)[0]
    res, tab, *_ = F.seat_audit(_with_seats(ed, models, s), np.random.default_rng(4), reps=100)
    assert tab["p_holm"][target] < 0.05
    assert res["max_abs_z_p_mc"] < 0.05


def test_leader_conditional_test_ignores_stake():
    sw = stable_window()
    rng = np.random.default_rng(5)
    # synthetic leaders drawn uniformly within committees: no flags
    fake = copy.deepcopy(sw)
    fake.leaders = rng.binomial(sw.seats, 0.2)
    res, _ = F.leader_audit(fake, rng)
    assert res["flagged_holm_0.05"] == 0
    assert res["loglik_ratio_vs_uniform"]["sqrt_stake_within_committee"] < 0


def test_saved_results_hold():
    s = json.load(open(HERE / "data" / "summary.json"))
    assert s["seats"]["flagged_holm_0.05"] == 0 and s["seats"]["flagged_bh_0.05"] == 0
    assert s["seats"]["X_total_p_mc"] > 0.05 and s["seats"]["G_cells_p_mc"] > 0.05
    lo, hi = s["beta_profile"]["lr95"]
    assert lo <= 0.5 <= hi
    assert s["leaders"]["flagged_holm_0.05"] == 0
    assert s["leaders"]["loglik_ratio_vs_uniform"]["sqrt_stake_within_committee"] < -20
    assert s["activators"]["p_uniform_mc"] > 0.05
    assert s["appeals_saved"]["seats_overlapping_earlier_rounds"][0] == 0
    assert s["studionet_control"]["seats_p_mc"] > 0.01
