"""The published numbers are what the data files say (guards README drift)."""
import csv
import json

from conftest import ROOT

S = json.loads((ROOT / "data" / "summary.json").read_text())


def incidents():
    with open(ROOT / "data" / "studionet_incidents.csv") as f:
        return {(r["incident"], r["studio_secondary"]): r for r in csv.DictReader(f)}


def test_exposure_numbers():
    e = S["studionet_exposure"]
    assert e["family_anywhere_in_chain"]["gpt-6.1-sol"] == 20
    assert e["gateway"] == {"llm-router": 16, "openrouter": 4}
    assert e["validators_with_a_single_gateway"] == 20


def test_router_hang_stalls_most_transactions():
    r = incidents()[("llm-router down (hang)", "True")]
    assert float(r["undetermined_pct"]) > 90


def test_studio_secondary_matters_only_for_fast_failures():
    inc = incidents()
    fast_with = float(inc[("llm-router down (fail_fast)", "True")]["undetermined_pct"])
    fast_without = float(inc[("llm-router down (fail_fast)", "False")]["undetermined_pct"])
    assert fast_with < fast_without


def test_sweep_monotone():
    with open(ROOT / "data" / "share_sweep.csv") as f:
        rows = list(csv.DictReader(f))
    for c in ("5", "7"):
        down = [float(r["undetermined_pct"]) for r in rows if r["committee"] == c and r["mode"] == "down"]
        assert down[0] == 0 and down[-1] == 100
        assert all(b >= a - 1.0 for a, b in zip(down, down[1:]))   # monotone within MC noise


def test_thresholds_present():
    t = S["thresholds"]
    assert 0 < t["c5_down"]["max_share_below_1pct"] < 0.5
    assert 0 <= t["c5_changed"]["max_share_below_1pct"] < 0.5


def test_readme_headline_numbers_match_the_data():
    readme = (ROOT / "README.md").read_text()
    inc = incidents()
    hang = float(inc[("llm-router down (hang)", "True")]["undetermined_pct"])
    fast = float(inc[("llm-router down (fail_fast)", "True")]["undetermined_pct"])
    assert f"{hang:.1f}%" in readme and f"{fast:.1f}%" in readme
    assert f"{S['studionet_exposure']['gateway_effective_n']:.2f}" in readme
    assert f"{S['observed']['transactions']} " in readme or f"{S['observed']['transactions']}," in readme
    chi = S["observed"]["disagree_by_family_chi2"]
    assert f"χ² = {chi['chi2']}" in readme
    t = S["thresholds"]
    assert int(100 * t["c5_down"]["max_share_below_1pct"]) == 25 and "**25%**" in readme
    assert int(100 * t["c5_changed"]["max_share_below_1pct"]) == 10 and "**10%**" in readme
