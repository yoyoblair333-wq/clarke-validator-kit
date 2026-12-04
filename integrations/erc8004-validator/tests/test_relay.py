"""relayer/relay.py: what it relays and everything it refuses."""
import json

import pytest

import relay as R
from conftest import BY_ID, CASES, fake_record, offline_result, req_text

C = "0x00000000000000000000000000000000000000e8"


def rec_for(cid, **kw):
    c = BY_ID[cid]
    return fake_record(req_text(cid), c["request_hash"], offline_result(c), **kw)


def test_relays_a_finalized_verdict():
    out = R.build(rec_for("S1"), req_text("S1").encode(), C, "0x" + "ab" * 20)
    assert out["args"]["response"] == 100 and out["args"]["tag"] == "gl:summarize"
    assert out["selector"] == "0x3d659a96" and out["data"].startswith("0x3d659a96")
    assert out["from_must_be"] == "0x70997970c51812dc3a010c7d01b50e0d17dc79c8"
    assert out["cross_check"].endswith("identical")


@pytest.mark.parametrize("cid", [c["id"] for c in CASES])
def test_every_case_relays_its_hand_score(cid):
    out = R.build(rec_for(cid), req_text(cid).encode(), C)
    assert out["args"]["response"] == BY_ID[cid]["hand_response"]


def test_refuses_soft_or_failed_consensus():
    for kw in ({"status": "ACCEPTED"}, {"status": "PENDING"}, {"result_name": "UNDETERMINED"},
               {"result_name": "MAJORITY_DISAGREE"}):
        with pytest.raises(R.Refused):
            R.build(rec_for("S1", **kw), req_text("S1").encode(), C)


def test_refuses_other_contract_and_other_request():
    with pytest.raises(R.Refused, match="not the validator contract"):
        R.build(rec_for("S1", to="0x" + "11" * 20), req_text("S1").encode(), C)
    with pytest.raises(R.Refused, match="other request bytes"):
        R.build(rec_for("S1"), req_text("S2").encode(), C)


def test_refuses_tampered_evidence_or_payload():
    c = BY_ID["S2"]
    out = json.loads(offline_result(c))
    ev = json.loads(out["evidence"])
    ev["response"] = 100
    bad = json.dumps({"response": out["response"], "evidence": json.dumps(ev)})
    with pytest.raises(R.Refused, match="responseHash"):
        R.build(fake_record(req_text("S2"), c["request_hash"], bad), req_text("S2").encode(), C)
    out["response"]["response"] = 100
    with pytest.raises(R.Refused, match="disagree"):
        R.build(fake_record(req_text("S2"), c["request_hash"], json.dumps(out)), req_text("S2").encode(), C)


def test_refuses_no_verdict():
    import ercval as E
    c = BY_ID["Q1"]
    req = E.ev_parse_request(req_text("Q1"))
    prep = E.ev_prepare(req)
    judged = {"status": "INVALID_OUTPUT", "labels": {}, "digest": "0" * 16, "removed": 0, "flags": []}
    scored = E.ev_score(prep, judged)
    assert scored == {"response": None, "verdict": "NO_VERDICT"}
    ev = E.ev_canon(E.ev_evidence(req, c["request_hash"], prep, judged, scored))
    from eth_hash.auto import keccak
    p = {"requestHash": c["request_hash"], "response": None, "responseURI": "", "responseHash": "0x" + keccak(ev.encode()).hex(),
         "tag": "gl:answer_question", "verdict": "NO_VERDICT", "validatorAddress": req["validatorAddress"], "agentId": "5"}
    with pytest.raises(R.Refused, match="no relayable response"):
        R.build(fake_record(req_text("Q1"), c["request_hash"], json.dumps({"response": p, "evidence": ev})),
                req_text("Q1").encode(), C)


def test_refuses_a_leader_error():
    r = rec_for("S1")
    import base64
    r["consensus_data"]["leader_receipt"][0]["result"] = base64.b64encode(b"\x01[EXPECTED] x").decode()
    with pytest.raises(R.Refused, match="did not return"):
        R.build(r, req_text("S1").encode(), C)
