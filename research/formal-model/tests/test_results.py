"""The published verdicts are what the TLC logs and conformance results say (guards drift)."""
import json

from conftest import ROOT

RES = ROOT / "results"
MC = {r["config"]: r for r in json.loads((RES / "model_checking.json").read_text())["runs"]}
CONF = json.loads((RES / "conformance.json").read_text())["results"]
SUMM = json.loads((RES / "conformance_summary.json").read_text())


def test_safety_run_is_complete_and_clean():
    r = MC["MC_safety.cfg"]
    assert r["verdict"] == "holds" and r["distinct_states"] > 1_000_000


def test_expected_violations_are_violations():
    for cfg, prop in [("MC_P03.cfg", "P03_LeaderNotAlsoVoter"),
                      ("MC_P02.cfg", "P02_ActivatorNeverLeads"),
                      ("MC_P04.cfg", "P04_OddVotingSet"),
                      ("MC_P05.cfg", "P05_AcceptQuorumFloor"),
                      ("MC_ban.cfg", "A08_BannedValidatorNeverVotes"),
                      ("MC_ban_seat.cfg", "A07_NoBannedValidatorSeated"),
                      ("MC_ban_leader.cfg", "A12_BannedNeverBecomesLeader")]:
        assert MC[cfg]["verdict"] == "violated" and MC[cfg]["property"] == prop


def test_conformance_summary_matches_rows():
    for src, s in SUMM.items():
        groups = {r.get("group") or r["id"] for r in CONF if r["source"] == src}
        assert s["path_classes"] == len(groups)
        assert s["classes_accepted"] + s["classes_rejected"] == len(groups)
        assert s["transactions_accepted"] + s["transactions_rejected"] == s["transactions"]


def test_headline_conformance_numbers():
    assert (SUMM["studionet"]["transactions"], SUMM["studionet"]["transactions_accepted"]) == (521, 520)
    assert (SUMM["bradbury"]["transactions"], SUMM["bradbury"]["transactions_accepted"]) == (4935, 4932)
    assert (SUMM["d3"]["transactions"], SUMM["d3"]["transactions_accepted"]) == (28292, 23797)


def test_window_variant_explains_both_leader_appeals():
    rej = {g["group"]: g["accepted_by_variant"] for g in SUMM["bradbury"]["rejected"]}
    assert rej == {"B5": [], "B6": ["leader-appeal-keeps-window"], "B7": ["leader-appeal-keeps-window"]}


def test_clarifications_remove_the_three_invariant_violations():
    assert MC["MC_fixes.cfg"]["verdict"] == "holds"


def test_liveness_needs_a_finalizer():
    assert MC["MC_live.cfg"]["verdict"] == "holds"
    assert MC["MC_live3.cfg"]["verdict"] == "holds" and MC["MC_live3.cfg"]["distinct_states"] > 1_000_000
    assert MC["MC_live_nofinalizer.cfg"]["verdict"] == "violated"
