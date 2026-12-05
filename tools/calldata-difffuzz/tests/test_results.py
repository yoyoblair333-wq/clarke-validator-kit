import json
import os

D = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
S = json.load(open(os.path.join(D, "summary.json")))
P = json.load(open(os.path.join(D, "prereg.json")))


def test_sizes_match_prereg():
    assert S["C1"]["n_values"] == P["claims"]["C1"]["n"] == 100000
    assert S["C2"]["n_mutants_total"] == P["claims"]["C2"]["n_mutants"] == 50000
    assert S["C2"]["n_inputs_total"] == S["C2"]["n_inputs"] + S["C2"]["withheld_inputs"]


def test_no_unexplained_divergence():
    assert "unexplained" not in S["C1"]["divergent_by_cause"]
    assert sum(S["C1"]["divergent_by_cause"].values()) == S["C1"]["divergent_values"]


def test_power_checks_fire():
    assert S["C1"]["power"]["broken-utf16sort"]["flagged"] >= 1
    assert S["C1"]["power"]["broken-negoff"]["flagged"] >= 1
    assert S["C2"]["power_P3_broken_overlong_flagged"] >= 1


def test_live_budget():
    L = json.load(open(os.path.join(D, "live", "run.json")))
    assert L["sent"] <= 20
    for k in ("requests", "requests_diagnose"):
        assert L[k]["max_in_60s"] <= 25


def test_verify_passed():
    assert json.load(open(os.path.join(D, "verify.json")))["pass"] is True
