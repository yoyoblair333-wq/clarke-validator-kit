"""The shared blindspot set is frozen and re-derivable; the pre-registration predates every transaction; the
motivating-fact audit matches the inputs."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data"


def test_blindspot_hash_and_rederivation():
    blob = (D / "blindspot_v1.json").read_bytes()
    assert (D / "blindspot_v1.sha256").read_text().split()[0] == hashlib.sha256(blob).hexdigest()
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "freeze_blindspot.py"), "--check"], capture_output=True, text=True)
    assert r.returncode == 0 and "identical: True" in r.stdout


def test_blindspot_shape():
    B = json.loads((D / "blindspot_v1.json").read_text())
    assert len(B["W"]) == 17 and len(B["R"]) == 34
    ids = [e["id"] for e in B["W"] + B["R"]]
    assert len(set(ids)) == len(ids)
    for e in B["W"]:
        assert any(r["accepted"] and r["err"] for r in e["rounds"])
    for e in B["R"]:
        assert not any(r["accepted"] and r["err"] for r in e["rounds"]) and e["reference_label"] == e["gold"]
    items = [json.loads(l) for l in (D / "inputs" / "jvs_items.jsonl").read_text().splitlines()]
    for e in B["W"] + B["R"]:
        it = items[e["text_pointer"]["line"] - 1]
        assert it["id"] == e["id"] and it["gold"] == e["gold"]
        assert hashlib.sha256((it["question"] + "\n" + it["text"]).encode()).hexdigest() == e["text_pointer"]["question_text_sha256"]


def test_prereg_before_first_transaction_and_pins():
    pre = json.loads((D / "prereg.json").read_text())
    run = json.loads((D / "live_run.json").read_text())
    first = min(s["sent_at"] for s in run["steps"] if s.get("tx"))
    assert pre["written_at_utc"] < first
    assert pre["pinned"]["data/blindspot_v1.json"] == hashlib.sha256((D / "blindspot_v1.json").read_bytes()).hexdigest()
    assert pre["pinned"]["contracts/burden_flip.py"] == hashlib.sha256((ROOT / "contracts" / "burden_flip.py").read_bytes()).hexdigest()


def test_budget():
    run = json.loads((D / "live_run.json").read_text())
    assert sum(1 for s in run["steps"] if s.get("tx")) <= 98
    assert len({s["name"] for s in run["steps"]}) == len(run["steps"])


def test_motivating_fact():
    r = json.loads((D / "results.json").read_text())["motivating_fact"]
    assert r["wrong_accepted"] == 68 and r["fallback_answers"] == 61
    assert r["legal_default_no_on_gold_yes"] + r["pmr_unknown"] == 61


def test_summary_reproducible():
    s = json.loads((D / "summary.json").read_text())
    r = json.loads((D / "results.json").read_text())
    assert s["C1"]["diff"] == r["C1"]["diff"] and s["C4"]["coverage"] == r["C4"]["coverage"]
