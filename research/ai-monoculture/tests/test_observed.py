"""Receipt analysis on a small synthetic fixture, and checks on the saved data."""
import csv
import json

from monoculture.chains import Candidate
from monoculture.observed import analyse, hhi, load_seats
from collections import Counter
from conftest import ROOT

REG = {"0xA": {"label": "policy:prd-gpt-6.1-sol", "gateway": "llm-router", "chain": [Candidate("gpt-6.1-sol", "llm-router")]},
       "0xB": {"label": "openai/gpt-6.1-sol", "gateway": "openrouter", "chain": [Candidate("gpt-6.1-sol", "openrouter")]},
       "0xC": {"label": "policy:prd-glm-5.3", "gateway": "llm-router", "chain": [Candidate("glm-5.3", "llm-router")]}}


def seat(addr, label, provider, mode, vote, used=(), fb=None):
    return {"address": addr, "label": label, "provider": provider, "mode": mode, "vote": vote,
            "execution_result": "SUCCESS", "llm_labels_used": list(used), "fallback_validator": fb,
            "genvm_error_code": None}


def fixture():
    r1 = {"consensus_round": "Rotate",
          "leader": [seat("0xA", "policy:prd-gpt-6.1-sol", "llm-router", "leader", None, ["policy:prd-gpt-6.1-sol"], "0xC"),
                     seat("0xA", "policy:prd-gpt-6.1-sol", "llm-router", "validator", "agree")],
          "validators": [seat("0xB", "openai/gpt-6.1-sol", "openrouter", "validator", "disagree", ["openai/gpt-6.1-sol"], "0xA"),
                         seat("0xC", "policy:prd-glm-5.3", "llm-router", "validator", "idle")]}
    r2 = {"consensus_round": "Accepted",
          "leader": [seat("0xC", "policy:prd-glm-5.3", "llm-router", "leader", None, ["openai/gpt-6.1-sol"], "0xB")],
          "validators": [seat("0xB", "openai/gpt-6.1-sol", "openrouter", "validator", "agree", ["openai/gpt-6.1-sol"], "0xC")]}
    return [{"hash": "0x1", "source": "research/x/data.csv", "created_at": "2026-12-04T00:00:00",
             "leader_only": False, "rounds": [r1, r2]}]


def test_analyse_counts():
    o = analyse(fixture(), REG)
    assert o["transactions"] == 1 and o["rounds"] == 2
    assert o["votes"] == {"leader": 2, "agree": 1, "disagree": 1, "idle": 1}
    assert o["llm_label_used_is_other"] == 1          # glm-5.3 leader billed to a gpt-6.1-sol provider
    assert o["rotation_committee_different"] == 1
    assert o["fallback_validator_stable"] is False    # 0xC had two different secondaries
    assert o["distinct_families_among_deciders"] == {1: 1, 2: 1}
    assert o["decider_gateways"]["llm-router+openrouter"] == 2


def test_hhi():
    h, n = hhi(Counter({"a": 1, "b": 1, "c": 2}))
    assert abs(h - 0.375) < 1e-12 and abs(n - 1 / 0.375) < 1e-12


def test_saved_seats_are_unique_and_from_listed_sources():
    txs = load_seats(ROOT / "data" / "seats.jsonl")
    with open(ROOT / "data" / "source_tx_hashes.csv") as f:
        listed = {r["hash"].lower() for r in csv.DictReader(f)}
    assert len(txs) > 500
    assert all(t["hash"].lower() in listed for t in txs)
    raw_lines = [l for l in (ROOT / "data" / "seats.jsonl").read_text().splitlines() if l.strip()]
    assert len(raw_lines) == len(txs)


def test_saved_seats_only_reference_known_validators():
    reg = json.loads((ROOT / "data" / "studionet_validators_raw.json").read_text())["result"]
    known = {v["address"].lower() for v in reg}
    txs = load_seats(ROOT / "data" / "seats.jsonl")
    seen = {s["address"].lower() for t in txs for r in t["rounds"] for s in r["leader"] + r["validators"]}
    assert seen <= known


def test_disagree_chi2_detects_a_difference_and_skips_small_tables():
    from monoculture.observed import disagree_chi2
    big = {"a": Counter(agree=90, disagree=10), "b": Counter(agree=60, disagree=40)}
    r = disagree_chi2(big)
    assert r["p"] < 1e-4 and r["min"] == 0.1 and r["max"] == 0.4
    assert disagree_chi2({"a": Counter(agree=5, disagree=1)}) is None
