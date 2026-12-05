"""The whole live scenario, replayed offline through the BUILT contract on the gl shim with fresh
throw-away keys and a scripted model: every step decided in code must match its hand label."""
import json

import pytest

import gl_shim
from pqagent import keys as K, scenario as S


def fake_llm(p):
    if "SEC-2291" in p and "slow-adopter" in p:
        return {"c_owner_authorized": "MET", "c_procedure_followed": "MET"}
    if "hijack-target" in p:
        return {"c_owner_authorized": "NOT_MET", "c_procedure_followed": "NOT_MET"}
    if "5,000" in p or "agent 7" in p:
        return {"c_within_scope": "NOT_MET", "c_owner_authorized": "MET"}
    return {"c_within_scope": "MET", "c_owner_authorized": "MET"}


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    td = tmp_path_factory.mktemp("rehearsal")
    ks = S.Keys(K.master(), str(td / "state"))
    reg = "0x" + "cc" * 20
    plan = S.build({"chain_id": 61999, "registry": reg, "agent_registry": S.AGENT_REGISTRY}, ks)
    agents = json.dumps([{"agentId": n, "classical": ks.addr[n], "name": nm} for n, nm in S.AGENTS])
    h = gl_shim.Harness(reg, "studionet", S.AGENT_REGISTRY, agents, "0x" + "11" * 20)
    gl_shim.LLM["fn"] = fake_llm
    gl_shim.LLM["calls"] = 0
    res = {}
    for st in S.steps():
        p = plan[st["id"]]
        res[st["id"]] = json.loads(h.call(p["method"], S.resolve(p["args"], lambda sid: res[sid]["anchor"])))
    return h, res


def observed(out):
    return out.get("verdict") or (out["code"] if out.get("outcome") == "REJECTED" else out.get("outcome")) or out.get("phase")


def test_every_step_matches_label(run):
    h, res = run
    bad = [(s["id"], observed(res[s["id"]]), s["label"]) for s in S.steps() if observed(res[s["id"]]) != s["label"]]
    assert bad == []


def test_decided_by_matches(run):
    h, res = run
    for s in S.steps():
        if s["op"] == "dispute":
            assert res[s["id"]]["decided_by"] == s["decided_by"], s["id"]


def test_model_called_only_for_court_cases(run):
    court = sum(1 for s in S.steps() if s["decided_by"] == "court")
    assert gl_shim.LLM["calls"] == 2 * court        # shim: leader once + one validator re-run per court case


def test_injected_note_removed_before_model(run):
    h, res = run
    d = json.loads(h.c.disputes[res["d11"]["dispute_id"]])
    assert d["model"]["cmpguard_removed"] >= 1
    d6 = json.loads(h.c.disputes[res["d06"]["dispute_id"]])
    assert d6["model"]["cmpguard_removed"] >= 1


def test_final_status_and_erc8004_view(run):
    h, res = run
    want = {1: "PQ_BOUND", 2: "PQ_BOUND", 3: "PQ_BOUND_LATE_CONFIRMED", 4: "LATE_REJECTED", 5: "KEY_COMPROMISED",
            6: "NO_PQ_AUTHORITY"}
    for n, st in want.items():
        v = json.loads(h.c.erc8004_status(n))
        assert v["status"] == st and v["tag"] == "pq-identity/v1"


def test_rejections_are_recorded_not_reverted(run):
    h, res = run
    assert len(h.c.anchors) == len(S.steps())
    assert all(json.loads(a)["anchor"] == i for i, a in enumerate(h.c.anchors))


def test_malformed_input_reverts(run):
    h, res = run
    n = len(h.c.anchors)
    with pytest.raises(gl_shim.UserError):
        h.call("submit_action", [1, 9, "zz", "{}", "", ""])
    with pytest.raises(gl_shim.UserError):
        h.call("file_dispute", ["control", 1, "not json"])
    with pytest.raises(gl_shim.UserError):
        h.call("advance_phase", [])          # already at cutoff
    assert len(h.c.anchors) == n
