"""The pre-registration exists, matches its hash, predates every transaction and was not edited."""
import hashlib
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load(*p):
    return json.load(open(os.path.join(ROOT, *p), encoding="utf-8"))


def test_hash_matches_and_run_log_carries_it():
    p = load("data", "prereg.json")
    body = json.dumps(p["registration"], sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    assert hashlib.sha256(body.encode()).hexdigest() == p["sha256"]
    assert load("data", "live", "run.json")["prereg_sha256"] == p["sha256"]


def test_registered_before_first_send():
    p, run = load("data", "prereg.json"), load("data", "live", "run.json")
    sends = [r["sent_at"] for b in ("precheck", "txs") for r in run[b].values() if r.get("sent_at")]
    assert sends and p["registered_at_utc"] < min(sends)
    assert p["registered_at_utc"] < run["contract"]["at"]


def test_five_claims_with_thresholds():
    claims = load("data", "prereg.json")["registration"]["claims"]
    assert [c["id"] for c in claims] == ["C1", "C2", "C3", "C4", "C5"]
    assert all(c["command"] and c["threshold"] for c in claims)


def test_deviation_logged_before_main_run():
    dev = load("data", "deviations.json")["deviations"][0]
    run = load("data", "live", "run.json")
    main = [r["sent_at"] for r in run["txs"].values() if r.get("sent_at")]
    assert dev["logged_at_utc"] < min(main)
    assert run["contract_v2"]["at"] < min(main)


def test_v1_prereg_contract_is_the_one_registered():
    p = load("data", "prereg.json")
    v1 = open(os.path.join(ROOT, "contracts", "noise_floor_v1.py"), "rb").read()
    assert hashlib.sha256(v1).hexdigest() == p["contract_sha256"]
