import hashlib
import json
import re

from tests.conftest import ROOT


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def test_prereg_hashes_hold():
    pre = json.load(open(ROOT / "data" / "prereg.json"))
    assert pre["inputs"]["modes_csv_sha256"] == sha(ROOT / "data" / "modes.csv.gz")
    assert pre["inputs"]["power_json_sha256"] == sha(ROOT / "data" / "power.json")
    assert pre["inputs"]["SOURCES.json_sha256"] == sha(ROOT / "data" / "inputs" / "SOURCES.json")


def test_inputs_match_sources():
    src = json.load(open(ROOT / "data" / "inputs" / "SOURCES.json"))
    for name, info in src["files"].items():
        assert sha(ROOT / "data" / "inputs" / name) == info["sha256"]


def test_prereg_thresholds_unchanged():
    pre = json.load(open(ROOT / "data" / "prereg.json"))
    rules = {h["id"]: h["pass"] for h in pre["hypotheses"] if "pass" in h}
    assert rules["C1"] == "OR < 1 and Holm-adjusted CMH p < 0.05"
    assert rules["C2"] == "ratio >= 1.5 and two-sided p < 0.05"
    assert len(pre.get("amendments", [])) == 1


def test_verify_report_all_pass():
    rep = json.load(open(ROOT / "data" / "verify_report.json"))
    assert rep["checks"] == rep["passed"] and rep["checks"] >= 80


def test_leak_scan_clean():
    ls = json.load(open(ROOT / "data" / "leak_scan.json"))
    assert ls["key_hits"] == 0 and ls["wording_hits"] == 0


def test_no_transactions_sent():
    S = json.load(open(ROOT / "data" / "summary.json"))
    assert S["studionet_transactions_sent"] == 0 and S["C3"]["run"] is False


def _fmt(x, n=2):
    return f"{x:.{n}f}"


def test_readme_numbers_match_summary():
    S = json.load(open(ROOT / "data" / "summary.json"))
    R = json.load(open(ROOT / "data" / "results.json"))
    txt = open(ROOT / "README.md").read()
    b, c = S["by_mode"]["blind"], S["by_mode"]["comparative"]
    needles = [
        f"OR **{_fmt(b['or'])}** [{_fmt(b['ci'][0])}, {_fmt(b['ci'][1])}]",
        f"OR **{_fmt(c['or'])}** [{_fmt(c['ci'][0])}, {_fmt(c['ci'][1])}]",
        f"**{_fmt(S['C2']['ratio'])}** [{_fmt(S['C2']['ci_low'])}, {_fmt(S['C2']['ci_high'])}]",
        f"{b['same'][0]} of {b['same'][1]}", f"{c['same'][0]} of {c['same'][1]}",
        f"OR {_fmt(S['atlas_replication']['or'], 3)} [{_fmt(S['atlas_replication']['ci'][0], 3)}, {_fmt(S['atlas_replication']['ci'][1], 3)}]",
        f"null median **{_fmt(S['K1']['blind']['null_median'], 3)}**",
        f"{S['informative_same_family_seats_by_mode']['blind']} of its {S['atlas_replication']['informative_same_family_seats']}",
        f"power **{_fmt(S['C3']['gate_b_power'], 3)}**",
    ]
    for n in needles:
        assert n in txt, n
    rep = json.load(open(ROOT / "data" / "verify_report.json"))
    assert f"**{rep['passed']} of {rep['checks']} checks agree**" in txt
    assert R["prereg_written_utc"] in txt
