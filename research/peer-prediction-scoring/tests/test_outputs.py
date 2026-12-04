"""The verdicts in summary.json follow from the numbers next to them, the verifier agreed, nothing leaked."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data"
S = json.loads((D / "summary.json").read_text())


def test_verdicts_follow_from_thresholds():
    assert S["verdicts"]["C1"] == (S["C1"]["spearman_ca_vs_gold"] >= 0.5)
    assert S["verdicts"]["C2"] == (S["C2"]["share_resamples_all_three_probes_bottom3"] >= 0.95)
    assert S["verdicts"]["null_label"] == (S["nulls"]["label_shuffle"]["median_abs_rho"] < 0.2)
    assert S["verdicts"]["null_identity"] == (S["nulls"]["identity_shuffle"]["median_abs_rho"] < 0.2)
    assert S["verdicts"]["C3"] is True and S["C3"]["transactions_sent"] <= 10


def test_c1_ci_contains_the_point_estimate():
    lo, hi = S["C1"]["ci95_item_bootstrap"]
    assert lo <= S["C1"]["spearman_ca_vs_gold"] <= hi


def test_verifier_agreed_on_everything():
    v = json.loads((D / "verify_report.json").read_text())
    assert v["passed"] == v["total"] and v["total"] >= 40


def test_leak_scan_clean():
    v = json.loads((D / "leak_scan.json").read_text())
    import os
    if os.path.exists(os.path.expanduser("~/.config/glkit/keys.json")):
        assert v["keys_checked"] > 0          # on the machine that holds the kit's keys, every key was checked
    assert v["key_hits"] == [] and v["pattern_hits"] == []


def test_always_agree_is_exactly_zero_on_chain():
    seat = [k for k, v in json.loads((D / "matrix_index.json").read_text())["seats"].items() if v == "S_always_agree"][0]
    live = json.loads((D / "live_run.json").read_text())
    for s in live["steps"]:
        if s["name"].startswith("compute"):
            got = {x.split(":")[0]: int(x.split(":")[1]) for x in s["returned"]["scores"]}
            assert got[seat] == 0
