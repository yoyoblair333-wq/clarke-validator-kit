"""The raw studionet records are the ones hashed in data/live/SHA256SUMS."""
import hashlib
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_raw_hashes():
    lines = open(os.path.join(ROOT, "data", "live", "SHA256SUMS")).read().split("\n")
    rows = [l.split() for l in lines if l.strip()]
    assert {r[1] for r in rows} == {"run.json", "transactions.jsonl.gz"}
    for want, name in rows:
        assert hashlib.sha256(open(os.path.join(ROOT, "data", "live", name), "rb").read()).hexdigest() == want


def test_crosscheck_all_agree():
    import json
    c = json.load(open(os.path.join(ROOT, "data", "crosscheck.json")))
    assert c["pass"] and all(x["agree"] for x in c["checks"]) and len(c["checks"]) >= 60
