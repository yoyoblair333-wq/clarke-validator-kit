import csv
import gzip
import json
from collections import Counter

from tests.conftest import ROOT


def labels():
    with gzip.open(ROOT / "data" / "modes.csv.gz", "rt") as f:
        return {r["hash"]: r for r in csv.DictReader(f)}


def test_eqbench_principles_map_to_modes():
    L = labels()
    want = {"strict": "blind", "strict_canonical": "blind", "custom": "blind",
            "comparative": "comparative", "noncomparative": "noncomparative"}
    n = 0
    for line in open(ROOT / "data" / "inputs" / "eqbench_runs.jsonl"):
        r = json.loads(line)
        h = r["tx"].lower()
        if h in L:
            assert L[h]["mode"] == want[r["principle"]]
            n += 1
    assert n >= 400


def test_league_and_comparator():
    L = labels()
    lg = json.load(open(ROOT / "data" / "inputs" / "league_season1.json"))
    ep = {k: v["config"]["ep"] for k, v in lg["contracts"].items()}
    for v in lg["txs"].values():
        h = v["tx"].lower()
        if h in L:
            exp = {"prompt_comparative": "comparative", "non_comparative": "noncomparative"}.get(ep[v["entry"]], "blind")
            assert L[h]["mode"] == exp
    cmp_ = json.load(open(ROOT / "data" / "inputs" / "comparator_run.json"))
    for v in cmp_["txs"].values():
        if v["tx"].lower() in L:
            assert L[v["tx"].lower()]["mode"] == "controlled_leader"


def test_no_sighted_study_labelled_blind_by_rule():
    scan = json.load(open(ROOT / "data" / "inputs" / "source_scan.json"))["studies"]
    sighted = {s for s, v in scan.items() if v["sighted_calls"]}
    assert sighted == {"research/equivalence-benchmark", "research/greybox-league", "tools/glmorph"}
    for r in labels().values():
        if r["mode"] == "blind" and r["source"] and not r["source"].startswith(("equivalence-benchmark", "greybox-league", "fee log")):
            assert "source scan found" not in r["source"]


def test_inventory_matches_file():
    inv = json.load(open(ROOT / "data" / "mode_inventory.json"))
    assert Counter(r["mode"] for r in labels().values()) == Counter(inv["by_mode"])
