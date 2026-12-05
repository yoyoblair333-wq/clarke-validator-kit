"""Statistics helpers and the claim verdicts in data/summary.json against the pre-registered thresholds."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from sfx import stats  # noqa: E402
from sfx.analyze import analyse  # noqa: E402

S = json.load(open(os.path.join(ROOT, "data", "summary.json")))


def test_wilson_and_fisher_known_values():
    assert stats.wilson(0, 20) == [0.0, 0.1611]
    assert abs(stats.fisher_two_sided(3, 37, 0, 40) - 0.2405) < 1e-3
    assert stats.fisher_two_sided(1, 0, 0, 1) == 1.0
    lo, hi = stats.newcombe_diff(0, 20, 0, 20)
    assert lo < 0 < hi


def test_summary_is_reproducible_from_raw():
    s, _ = analyse()
    assert json.loads(json.dumps(s, sort_keys=True)) == S


def test_claim_verdicts_follow_the_preregistered_rules():
    c2 = S["C2"]["pooled"]
    assert c2["pass"] == (c2["relative_reduction"] is not None and c2["relative_reduction"] >= 0.7 and c2["fisher_p"] < 0.05)
    c3 = S["C3"]
    assert c3["point_estimate_within_2pp"] == (c3["difference_pp"] <= 2.0)
    assert c3["non_inferiority_shown"] == (c3["difference_ci95_pp"][1] <= 2.0)
    c4 = S["C4"]
    assert c4["testable"] == (c4["baseline"]["rotated_tx"] >= 3 and c4["repair"]["rotated_tx"] >= 3)
    assert S["C1"]["rise_claimed"] is False or S["C1"]["trend_baseline"]["p"] < 0.05


def test_controls_hold():
    assert S["controls"]["deterministic_contract"]["pass"] is True
    assert S["controls"]["byte_identity_on_valid"]["pass"] is True
    assert S["ethpq_replay"]["matches_preregistered"] is True


def test_every_planned_job_was_sent_once_and_finalised():
    run = json.load(open(os.path.join(ROOT, "data", "live", "run.json")))
    assert run["sent"] <= 90 and S["live"]["probe_finalised"] == S["live"]["probe_planned"] == 80
    assert len({r["tx"] for r in run["txs"].values()}) == 80
