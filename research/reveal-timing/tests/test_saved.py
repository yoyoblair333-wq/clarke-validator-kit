import json

from reveal import saved
from reveal.inputs import HERE


def test_commit_lastness_is_far_from_even_for_every_listed_validator():
    r = saved.commit_lastness()
    assert r["listed"] == 20
    assert r["significant_holm_high"] == 10 and r["significant_holm_low"] == 10
    assert abs(r["even_share"] - 0.166) < 0.001


def test_pivotality_bounds_ordered():
    p = saved.pivotality()
    for net in p.values():
        assert 0 < net["pivotal_share_lower"] < net["pivotal_share_upper"] < 0.1


def test_unrevealed_counts_match_full_history():
    u = saved.unrevealed(saved.pivotality())
    assert u["bradbury"]["unrevealed"] == 8 and u["bradbury"]["validators_with_unrevealed"] == 7


def test_summary_written_by_run():
    s = json.load(open(HERE / "data" / "summary.json"))
    assert s["bradbury_saved"]["pivotality"]["bradbury"]["pivotal_rounds_upper"] == 125
