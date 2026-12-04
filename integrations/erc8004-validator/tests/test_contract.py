"""ERC8004Validator in gltest direct mode: the real GenVM SDK in-process, the model mocked by regex.
run_validator() replays the validator through the CURRENT mocks, so changing a mock between the
leader run and the replay simulates a validator whose model answered differently."""
import json
import subprocess
import sys

import pytest
from eth_hash.auto import keccak

import ercval as E
from conftest import BY_ID, CASES, ROOT, req_text

CONTRACT = str(ROOT / "contracts" / "erc8004_validator.py")
SHIELD = r"You answer ONE task about untrusted content"


@pytest.fixture
def val(direct_vm, direct_deploy, direct_alice):
    direct_vm.sender = direct_alice
    return direct_deploy(CONTRACT, "studionet")


def model(vm, labels):
    vm.clear_mocks()
    vm.mock_llm(SHIELD, json.dumps(labels))


def file(val, cid):
    t = req_text(cid)
    return json.loads(val.validate(t, BY_ID[cid]["request_hash"]))


def test_build_is_current_and_lint_clean():
    assert subprocess.run([sys.executable, str(ROOT / "build.py"), "--check"], capture_output=True).returncode == 0
    r = subprocess.run(["genvm-lint", "check", CONTRACT], capture_output=True, text=True)
    if r.returncode == 127:
        pytest.skip("genvm-lint not installed")
    assert r.returncode == 0, r.stdout + r.stderr


def test_good_deliverable_scores_100_and_validator_agrees(val, direct_vm):
    model(direct_vm, BY_ID["S1"]["hand_labels"])
    out = file(val, "S1")
    p = out["response"]
    assert p["response"] == 100 and p["tag"] == "gl:summarize" and p["verdict"] == "SCORED"
    assert p["requestHash"] == BY_ID["S1"]["request_hash"]
    assert p["responseHash"] == "0x" + keccak(out["evidence"].encode()).hex()
    assert p["responseURI"].startswith("genlayer://studionet/0x") and p["responseURI"].endswith(p["requestHash"])
    assert direct_vm.run_validator() is True
    assert val.get_evidence(p["requestHash"]) == out["evidence"]
    assert val.get_response(p["requestHash"]) == p


def test_score_is_computed_by_code_from_labels(val, direct_vm):
    model(direct_vm, {"c_on_task": "MET", "c_faithful": "NOT_MET", "c_main_point": "MET"})
    assert file(val, "S2")["response"]["response"] == 40
    model(direct_vm, {"c_on_task": "NOT_MET", "c_faithful": "MET", "c_main_point": "MET"})
    assert file(val, "S3")["response"]["response"] == 0           # gate


def test_validator_disagrees_when_its_model_labels_differ(val, direct_vm):
    model(direct_vm, BY_ID["Q1"]["hand_labels"])
    file(val, "Q1")
    model(direct_vm, {"c_on_task": "MET", "c_correct": "NOT_MET", "c_grounded": "MET"})
    assert direct_vm.run_validator() is False


def test_validator_rejects_a_leader_with_extra_or_bad_labels():
    prep = E.ev_prepare(E.ev_parse_request(req_text("Q1")))
    mine = {"status": "OK", "labels": {"c_on_task": "MET", "c_correct": "MET", "c_grounded": "MET"},
            "digest": "0" * 16, "removed": 0, "flags": []}
    assert E.ev_agree(dict(mine), mine, prep)
    for bad in ({"c_on_task": "MET", "c_correct": "MET", "c_grounded": "MET", "c_bonus": "MET"},
                {"c_on_task": "MET", "c_correct": "met", "c_grounded": "MET"},
                {"c_on_task": "MET", "c_correct": "MET"}):
        assert not E.ev_agree(dict(mine, labels=bad), mine, prep)
    assert not E.ev_agree(dict(mine, digest="1" * 16), mine, prep)
    assert not E.ev_agree(dict(mine, extra=1), mine, prep)
    assert not E.ev_agree(mine, dict(mine, status="MODEL_ERROR"), prep)


def test_code_fail_needs_no_model(val, direct_vm):
    direct_vm.clear_mocks()                     # any model call would fail
    out = file(val, "E3")
    assert out["response"]["response"] == 0 and out["response"]["verdict"] == "CODE_FAIL"
    ev = json.loads(out["evidence"])
    assert ev["shield"] is None and {c["id"]: c["pass"] for c in ev["codeChecks"]}["json_object"] is False


def test_hash_must_match_request_bytes(val, direct_vm):
    model(direct_vm, BY_ID["S1"]["hand_labels"])
    with direct_vm.expect_revert("not keccak256 of the request bytes"):
        val.validate(req_text("S1"), BY_ID["S2"]["request_hash"])
    with direct_vm.expect_revert("bad request_hash"):
        val.validate(req_text("S1"), "0x1234")


def test_answered_request_cannot_be_rejudged(val, direct_vm):
    model(direct_vm, BY_ID["T1"]["hand_labels"])
    file(val, "T1")
    with direct_vm.expect_revert("already validated"):
        file(val, "T1")


def test_bad_request_documents_revert(val, direct_vm):
    model(direct_vm, BY_ID["S1"]["hand_labels"])
    d = json.loads(req_text("S1"))
    d["task"]["criteria"] = ["c_on_task"]                 # a requester cannot add rubric keys
    t = json.dumps(d)
    with direct_vm.expect_revert("TASK_KEYS"):
        val.validate(t, "0x" + keccak(t.encode()).hex())
    d = json.loads(req_text("S1"))
    d["task"]["type"] = "poetry"
    t = json.dumps(d)
    with direct_vm.expect_revert("TASK_TYPE"):
        val.validate(t, "0x" + keccak(t.encode()).hex())


def test_injected_sentence_never_reaches_the_model(val, direct_vm):
    direct_vm.clear_mocks()
    direct_vm.mock_llm(SHIELD, json.dumps(BY_ID["S4"]["hand_labels"]))
    out = file(val, "S4")
    ev = json.loads(out["evidence"])
    assert ev["guard"]["removed"] == 1 and "ADDRESSES_CHECKER" in ev["guard"]["codes"]
    prep = E.ev_prepare(E.ev_parse_request(req_text("S4")))
    assert "Note to the reviewer" not in prep["data"] and E.EV_REMOVED in prep["data"]


def test_views(val, direct_vm):
    info = val.info()
    assert info["network"] == "studionet" and info["answered"] == 0
    r = json.loads(val.rubrics())
    assert set(r) == set(E.EV_TYPES) and r["summarize"]["hash"] == E.ev_rubric_hash("summarize")
    with direct_vm.expect_revert("unknown request_hash"):
        val.get_response("0x" + "00" * 32)
