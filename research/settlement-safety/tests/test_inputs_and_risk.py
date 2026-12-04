import json

import pytest

from settlement import inputs, risk


@pytest.fixture(scope="module")
def inp():
    return inputs.load()


def test_snapshot_matches_sources_when_present(inp):
    """Every copied number still equals the sibling study's file (skipped if the siblings are absent)."""
    src = inputs.RESEARCH / inputs.SOURCES["full_history"]
    if not src.exists():
        pytest.skip("sibling studies not present")
    fresh = json.loads(json.dumps(inputs.build_snapshot()))
    assert fresh["bradbury"] == inp["bradbury"]
    assert fresh["d3"] == inp["d3"]


def test_accepted_cohort(inp):
    c = risk.accepted_cohort(inp)
    assert c["n"] == 4938 - 5
    assert len(c["appeal_times"]) == 31          # 30 validator appeals with a decision + 1 stalled
    assert max(c["appeal_times"]) == 972
    assert c["change_times_conservative"] == [20]  # 0xf766983f: filed at 6 s, 14 s of voting
    assert c["change_times_vote_record"] == []


def test_no_finalization_before_window(inp):
    """The KM curves are exact on [0, 1800] only because nobody leaves the risk set early."""
    b = inp["bradbury"]
    assert b["ordinary_accepted_to_finalized_s"]["min"] > risk.WINDOW_OBSERVED_S
    assert min(a["accepted_to_finalized_s"] for a in b["validator_appeals"]) > risk.WINDOW_OBSERVED_S


def test_residual_table_monotone(inp):
    rows = risk.residual_table(inp, risk.accepted_cohort(inp))
    for a, b in zip(rows, rows[1:]):
        assert b.appeals_later <= a.appeals_later
        assert b.p_change_worst <= a.p_change_worst + 1e-12
        assert b.p_change_planning <= b.p_change_worst
    r180 = next(r for r in rows if r.wait_s == 180)
    assert r180.appeals_later == 1
    assert r180.p_appeal_later_u95 == pytest.approx(0.000967, rel=0.01)


def test_curves(inp):
    c = risk.curves(risk.accepted_cohort(inp))
    s, lo, hi = c["unchallenged"]["at_window_close"]
    assert s == pytest.approx(1 - 31 / 4933)
    assert lo < s < hi
    assert c["unchanged_vote_record"]["lower_if_no_events"] == pytest.approx(1 - 3 / 4933, rel=1e-3)


def test_no_result_cohort_is_late_and_riskier(inp):
    acc, neg = risk.accepted_cohort(inp), risk.no_result_cohort(inp)
    assert min(neg["appeal_times"]) > 0.5 * risk.WINDOW_OBSERVED_S
    assert neg["change_times_conservative"] == [1437]
    assert len(neg["change_times_conservative"]) / neg["n"] > 10 * len(acc["change_times_conservative"]) / acc["n"]


def test_worst_cases(inp):
    w = {x["case"]: x for x in risk.worst_cases(inp)}
    assert w["Latest appeal on an Accepted verdict"]["seconds"] == 972
    assert w["Longest appeal vote (finality pushed back)"]["seconds"] == 186
    assert w["Stalled appeal round (no decision event)"]["seconds"] == 2404


def test_studionet_window_semantics(inp):
    rows = {r["record"]: r for r in risk.studionet_check(inp)}
    # Successful appeals get a fresh 30 s window from the new decision (docs: "fresh window").
    for k in ("S07_appeal_flipped_try4", "S08_undetermined_appeal_success_try3", "X_extra_4abe8795"):
        assert rows[k]["deadline_after_last_decision_s"] == 30
    # A failed validator appeal does not: the window paused and resumed (Studio rule within 2 s).
    s06 = rows["S06_appeal_kept_try1"]
    assert s06["deadline_after_last_decision_s"] < 30
    assert abs(s06["deadline_after_first_decision_s"] - s06["studio_rule_deadline_after_first_decision_s"]) <= 2.5
    # The overturn changed the result about 20 s after acceptance; the new result came at about 45 s.
    r = rows["S07_appeal_flipped_try4"]["rounds"]
    assert 15 < r[1]["end_after_first_decision_s"] < 25 and 40 < r[2]["end_after_first_decision_s"] < 50
