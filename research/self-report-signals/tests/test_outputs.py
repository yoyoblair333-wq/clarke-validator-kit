"""Outputs are consistent with each other and with the pre-registered pass rules."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
R = json.loads((ROOT / "data" / "results.json").read_text())


def test_pass_rules_applied_as_registered():
    assert R["S1"]["pass"] == (R["S1"]["auroc"] >= 0.70)
    s2 = R["S2"]
    if s2["n_w"] and s2["n_r"]:
        assert s2["pass"] == (s2["fix"] / s2["n_w"] >= 0.25 and s2["break"] / s2["n_r"] <= 0.10)


def test_sp_does_not_move_unanimous_rounds():
    assert R["S2_all"]["flips_on_unanimous"] == 0


def test_live_compare_pass():
    c = json.loads((ROOT / "data" / "live_compare.json").read_text())
    assert c["total"] == 2 and c["identical"] == 2


def test_counts_consistent():
    assert R["by_role"]["W"]["accepted"] + R["by_role"]["R"]["accepted"] == R["accepted"]
    assert R["by_role"]["W"]["wrong"] + R["by_role"]["R"]["wrong"] == R["accepted_wrong"]
    assert R["S3_offline"]["leader"]["n"] + 0 <= R["accepted"] + len(R["score_items_dropped"])
