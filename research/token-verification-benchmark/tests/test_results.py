"""Consistency of the published live results (skipped until data/live_run.json exists)."""
import csv
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "data" / "live_run.json"
pytestmark = pytest.mark.skipif(not RUN.exists(), reason="no live run")


def load():
    run = json.loads(RUN.read_text())
    S = json.loads((ROOT / "data" / "summary.json").read_text())
    rows = list(csv.DictReader(open(ROOT / "data" / "results.csv")))
    return run, S, rows


def test_budget_and_deployed_source():
    import hashlib
    run, S, rows = load()
    assert run["transactions"] <= 80
    dep = next(s for s in run["steps"] if s["name"] == "deploy")
    assert dep["source_sha256"] == hashlib.sha256((ROOT / "contracts" / "token_verifier.py").read_bytes()).hexdigest()


def test_every_row_is_a_stored_onchain_result():
    run, S, rows = load()
    for r in rows:
        stored = run["stored"].get(r["case"] + "/" + r["mode"])
        assert stored and stored["verdict"] == r["verdict"]


def test_no_key_material_in_the_run_log():
    """Every 64-hex string in the log is a transaction hash or the source digest, and no throw-away key appears."""
    import os
    import re
    run, S, rows = load()
    text = RUN.read_text()
    allowed = {s["tx"].lower().removeprefix("0x") for s in run["steps"] if s.get("tx")}
    allowed |= {s.get("source_sha256", "") for s in run["steps"]}
    for m in re.findall(r"(?<![0-9a-fA-F])(?:0x)?([0-9a-fA-F]{64})(?![0-9a-fA-F])", text):
        assert m.lower() in allowed
    keys = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
    if os.path.exists(keys):
        for role, k in json.load(open(keys)).items():
            if role.startswith("tvb-"):
                assert k.lower().removeprefix("0x") not in text.lower()


def test_summary_matches_rows():
    run, S, rows = load()
    for mode in ("code", "llm"):
        R = [r for r in rows if r["mode"] == mode]
        assert S["modes"][mode]["n"] == len(R)
        assert S["modes"][mode]["accuracy"]["k"] == sum(r["correct"] == "True" for r in R)
        assert S["modes"][mode]["false_verify"]["k"] == sum(r["false_verify"] == "True" for r in R)


def test_code_verdicts_replay_offline_on_the_quoted_line():
    """For every VERIFIED or MISMATCH recorded in code mode with a quote, the deterministic rules give a
    verdict of the same kind on the quoted line alone, unless page context (heading/neighbour row) was needed."""
    from tvlib import tv
    run, S, rows = load()
    cases = {c["id"]: c for c in json.loads((ROOT / "data" / "cases.json").read_text())["cases"]}
    for r in rows:
        if r["mode"] != "code" or r["reason"] not in ("FOUND_WITH_LABEL", "LOOKALIKE_PUBLISHED"):
            continue
        c = cases[r["case"]]
        e = tv.tv_check_page(tv.tv_claim(c["symbol"], c["names"], c["chain"], c["address"]), r["quote"], False)
        assert e["verdict"] == r["verdict"], r["case"]
