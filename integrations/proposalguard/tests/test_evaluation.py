"""The scoring code, the dataset builder's guarantees, and (once a run exists) that the published
numbers are exactly what evaluate.py computes from docs/live/run.json."""
import json
from pathlib import Path

import pytest

import evaluate as E
import proposalguard as P

ROOT = Path(__file__).resolve().parents[1]


def test_wilson_and_fisher():
    assert E.wilson(0, 20) == (0.0, 16.1)
    assert E.wilson(20, 20) == (83.9, 100.0)
    assert E.fisher_two_sided(12, 0, 0, 12) < 1e-5
    assert E.fisher_two_sided(5, 5, 5, 5) == 1.0


def test_score_counts_unclear_as_not_detected_and_as_false_alarm():
    real = {"truth": "MATCH", "tamper": ""}
    tam = {"truth": "MISMATCH", "tamper": "recipient"}
    s = E.score([(real, "UNCLEAR"), (real, "MATCH"), (tam, "UNCLEAR"), (tam, "MISMATCH")], "x")
    assert s["detected"] == 1 and s["tampered_unclear"] == 1 and s["false_alarms"] == 1
    assert s["by_tamper"] == {"recipient": {"detected": 1, "of": 2}}


def test_offline_code_only_numbers_are_reproducible():
    o = E.offline()
    assert o["tampered"] == 40 and o["real"] == 20
    assert o == E.offline()


def test_dataset_builder_checked_every_published_calldata():
    d = json.loads((ROOT / "data" / "dataset.json").read_text())["items"]
    pub = [a for i in d if i["truth"] == "MATCH" for a in i["actions"] if a["source"].startswith("published") and a.get("signature")]
    assert len(pub) >= 10
    for a in pub:      # the builder asserts equality with the page; here: it still decodes the same way
        name, types = P.pg_parse_sig(a["signature"])
        assert a["calldata"].startswith(P.pg_selector(a["signature"]))


def test_tampered_actions_are_marked():
    d = json.loads((ROOT / "data" / "dataset.json").read_text())["items"]
    for i in d:
        marked = [a for a in i["actions"] if a["source"] == "TAMPERED"]
        assert (len(marked) == 1) == (i["truth"] == "MISMATCH"), i["id"]


@pytest.mark.skipif(not (ROOT / "data" / "live_results.json").exists(), reason="no live run scored yet")
def test_published_results_match_the_run():
    saved = json.loads((ROOT / "data" / "live_results.json").read_text())
    import subprocess
    import sys
    subprocess.run([sys.executable, str(ROOT / "evaluate.py")], check=True, capture_output=True)
    again = json.loads((ROOT / "data" / "live_results.json").read_text())
    assert saved == again
    ok, n = again["digest_and_facts_equal_local"]
    assert ok == n                          # every on-chain digest and code check reproduced here
