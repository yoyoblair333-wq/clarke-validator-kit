"""Regression tests for the studionet scenario study. No network access needed.

    SIM=<path to genlayer-fee-distribution-simulator> pytest -q tests/

The recorded transactions in data/raw/ are compared with the Labs simulator, so these tests fail
if the simulator's fee rules change in a way that no longer reproduces what studionet settled.
"""
import glob
import hashlib
import json
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import compare  # noqa: E402
import to_sim  # noqa: E402

RAW = sorted(glob.glob(os.path.join(ROOT, "data", "raw", "*.json")))
MANIFEST = json.load(open(os.path.join(ROOT, "data", "manifest.json")))
SIM_OK = os.path.isdir(os.path.join(os.environ.get("SIM", to_sim.SIM), "src", "fee_simulator"))
needs_sim = pytest.mark.skipif(not SIM_OK, reason="set SIM to a clone of genlayer-fee-distribution-simulator")


def settled():
    for p in RAW:
        tx = json.load(open(p))
        if tx.get("status") == "FINALIZED" and tx["data"]["fee_accounting"].get("settlement_rounds"):
            yield os.path.basename(p)[:-5], tx


def test_raw_files_match_manifest():
    """The raw studionet records are the published snapshot (sha256 per file)."""
    got = {os.path.basename(p): hashlib.sha256(open(p, "rb").read()).hexdigest() for p in RAW}
    assert got == MANIFEST["raw_sha256"]


@pytest.mark.parametrize("name,tx", list(settled()))
def test_sender_bill_identity(name, tx):
    """Studio charges the sender execution + time units x price + a 15% overlay, nothing else."""
    b = compare.sender_bill(tx)
    assert b["identity_holds"], b
    assert b["overlay_rule_holds"], b


@needs_sim
@pytest.mark.parametrize("name,tx", list(settled()))
def test_simulator_reproduces_network_settlement(name, tx):
    """Per round, time units paid to leader + validators (+ any forfeited bond) are equal, and the
    appellant's bond and payout are equal, when the leader's vote is taken as Studio recorded it."""
    r = compare.compare(name, tx, {})
    assert r["sim_own"]["invariants"] == "pass"
    expected = MANIFEST["expected_match"].get(name, True)
    assert r["sim_own"]["match"] is expected, json.dumps(r["sim_own"]["rounds"])


@needs_sim
@pytest.mark.parametrize("name,tx", list(settled()))
def test_leader_convention_only_matters_when_the_leader_dissents(name, tx):
    """Forcing the leader's vote to AGREE (the protocol convention) can only change the result in
    transactions where Studio's leader voted something other than agree on its own receipt. (It
    need not change it there: a leader in the minority either way, or a skipped round, pays the
    same.)"""
    r = compare.compare(name, tx, {})
    leader_dissent = any(
        isinstance(v, list) and v[0] == "LEADER_RECEIPT" and v[1] != "AGREE"
        for _, _, atts in to_sim.structure(tx) for a in atts for v in a.values())
    if not leader_dissent:
        assert r["sim_agree"]["match"] == r["sim_own"]["match"]


@needs_sim
def test_leader_convention_changes_some_results():
    changed = [n for n, tx in settled() if not compare.compare(n, tx, {})["sim_agree"]["match"]]
    assert len(changed) == MANIFEST["leader_convention_changes"]


def test_mapping_of_a_synthetic_round():
    """Rotation + idle + leader timeout mapping, without the network or the simulator."""
    rec = lambda mode, vote, a, err=None: {"mode": mode, "vote": vote, "node_config": {"address": a},  # noqa: E731
                                           "genvm_result": {"error_code": err} if err else {}}
    tx = {"consensus_history": {"consensus_results": [
        {"consensus_round": "Leader Rotation",
         "leader_result": [rec("leader", None, "0xA"), rec("validator", "disagree", "0xA")],
         "validator_results": [rec("validator", "disagree", "0xB"), rec("validator", "idle", "0xC")]},
        {"consensus_round": "Leader Timeout",
         "leader_result": [rec("leader", None, "0xD", "CONSENSUS_LEADER_EXEC_TIMEOUT")], "validator_results": []},
    ]}}
    st = to_sim.structure(tx)
    assert [(k, o, len(a)) for k, o, a in st] == [("normal", "Leader Timeout", 2)]
    first, second = st[0][2]
    assert first == {"0xa": ["LEADER_RECEIPT", "DISAGREE"], "0xb": "DISAGREE", "0xc": "TIMEOUT"}
    assert second == {"0xd": ["LEADER_TIMEOUT", "NA"]}
    assert to_sim.structure(tx, leader_mode="agree")[0][2][0]["0xa"] == ["LEADER_RECEIPT", "AGREE"]
