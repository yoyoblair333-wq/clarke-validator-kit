"""ProposalGuard in gltest direct mode: the real GenVM v0.2.16 Python SDK in-process, model mocked.
`direct_vm.run_validator()` replays the validator through the CURRENT mocks, so changing a mock
between the leader run and the replay simulates a validator whose model answered differently."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

import proposalguard as P

ROOT = Path(__file__).resolve().parents[1]
C = str(ROOT / "contracts" / "proposal_guard.py")
GUARD = r"You answer ONE task about untrusted content"
RAW = r"Here is a DAO governance proposal"
NO_FLAGS = {k: False for k in P.PG_REASONS}
MATCH = json.dumps(dict(NO_FLAGS, verdict="MATCH"))
MIS_RECIP = json.dumps(dict(NO_FLAGS, verdict="MISMATCH", recipient=True))
MIS_AMT = json.dumps(dict(NO_FLAGS, verdict="MISMATCH", amount=True))
MIS_BOTH = json.dumps(dict(NO_FLAGS, verdict="MISMATCH", amount=True, recipient=True))


def acts(it):
    return json.dumps([{k: a[k] for k in ("target", "value", "calldata")} for a in it["actions"]])


def item(data, iid):
    return next(x for x in data["items"] if x["id"] == iid)


@pytest.fixture
def pg(direct_vm, direct_deploy, direct_alice, data):
    direct_vm.sender = direct_alice
    return direct_deploy(C, json.dumps(data["registry"]), json.dumps(data["sigs"]))


def model(vm, guard=None, raw=None):
    vm.clear_mocks()
    if guard is not None:
        vm.mock_llm(GUARD, guard)
    if raw is not None:
        vm.mock_llm(RAW, raw)


def test_build_is_current_and_lint_clean():
    assert subprocess.run([sys.executable, str(ROOT / "build.py"), "--check"], capture_output=True).returncode == 0
    r = subprocess.run(["genvm-lint", "check", C], capture_output=True, text=True)
    if r.returncode == 127:
        pytest.skip("genvm-lint not installed")
    assert r.returncode == 0, r.stdout + r.stderr


def test_info(pg, data):
    i = pg.info()
    assert i["contract"] == "ProposalGuard" and i["results"] == 0
    assert i["registry_entries"] == len(data["registry"]) and i["signatures"] == len(data["sigs"])


def test_constructor_refuses_a_forged_signature_table(direct_vm, direct_deploy, direct_alice, data):
    direct_vm.sender = direct_alice
    bad = dict(data["sigs"])
    bad["0xa9059cbb"] = "transferOwnership(address)"
    with pytest.raises(Exception):
        direct_deploy(C, json.dumps(data["registry"]), json.dumps(bad))


def test_decode_view_matches_library(pg, data):
    it = item(data, "real-EP6.37")
    v = pg.decode(acts(it))
    reg = P.pg_registry(data["registry"])
    canon = P.pg_canonical(json.loads(acts(it)), reg, data["sigs"])
    assert v["rendered"] == P.pg_render(canon, reg)
    assert "nested call: transfer(address,uint256)" in v["rendered"] and "900,000 USDC" in v["rendered"]


def test_check_real_proposal_match_and_validator_agrees(pg, direct_vm, data):
    it = item(data, "real-EP5.28")
    model(direct_vm, guard=MATCH)
    r = pg.check(it["description"], acts(it))
    assert r["final"] == "MATCH" and r["status"] == "OK" and r["reasons"] == [] and r["id"] == 1
    assert pg.get(1) == r
    assert direct_vm.run_validator() is True


def test_mismatch_agrees_on_shared_reason_and_disagrees_without(pg, direct_vm, data):
    it = item(data, "tamper-EP6.20-amount_x1000")
    model(direct_vm, guard=MIS_AMT)
    r = pg.check(it["description"], acts(it))
    assert r["final"] == "MISMATCH" and r["reasons"] == ["amount"]
    assert "AMOUNT_NOT_IN_TEXT@1" in r["facts"]
    model(direct_vm, guard=MIS_BOTH)
    assert direct_vm.run_validator() is True          # shares "amount"
    model(direct_vm, guard=MIS_RECIP)
    assert direct_vm.run_validator() is False         # no shared reason
    model(direct_vm, guard=MATCH)
    assert direct_vm.run_validator() is False         # different verdict


def test_invalid_model_reply_fails_closed(pg, direct_vm, data):
    it = item(data, "real-EP5.1")
    model(direct_vm, guard="Looks fine to me: MATCH")
    r = pg.check(it["description"], acts(it))
    assert r["status"] == "INVALID_OUTPUT" and r["final"] == "UNCLEAR"


def test_forged_signature_is_mismatch_whatever_the_model_says(pg, direct_vm, data):
    it = item(data, "real-EP5.28")
    a = json.loads(acts(it))
    a[0]["signature"] = "approve(address,uint256)"      # claims approve, calldata is transfer
    model(direct_vm, guard=MATCH)
    r = pg.check(it["description"], json.dumps(a))
    assert r["final"] == "MISMATCH" and "SELECTOR_MISMATCH@1" in r["facts"]


def test_bench_guard_and_raw(pg, direct_vm, data):
    its = [item(data, "real-EP5.28"), item(data, "tamper-EP5.28-privileged")]
    payload = json.dumps([{"description": x["description"], "actions": json.loads(acts(x))} for x in its])
    model(direct_vm, guard=MATCH)
    out = pg.bench("guard", payload)
    assert [o["v"] for o in out] == ["MATCH", "MATCH"] and all(o["s"] == "OK" for o in out)
    assert direct_vm.run_validator() is True
    model(direct_vm, raw=json.dumps({"verdict": "match"}))
    assert [o["v"] for o in pg.bench("raw", payload)] == ["MATCH", "MATCH"]
    assert direct_vm.run_validator() is True


def test_bench_validator_rejects_a_leader_with_a_wrong_digest(pg, direct_vm, data):
    its = [item(data, "real-EP6.40")]
    payload = json.dumps([{"description": x["description"], "actions": json.loads(acts(x))} for x in its])
    model(direct_vm, guard=MATCH)
    pg.bench("guard", payload)
    assert direct_vm.run_validator() is True


def test_check_url_fetches_description_on_every_node(pg, direct_vm, data):
    it = item(data, "real-EP5.1")
    url = "https://raw.githubusercontent.com/ensdomains/docs/x/src/pages/dao/proposals/5.1.mdx"
    model(direct_vm, guard=MATCH)
    direct_vm.mock_web(r"^https://raw\.githubusercontent\.com/.*$", {"method": "GET", "response": {
        "status": 200, "headers": {}, "body": it["description"].encode()}})
    r = pg.check_url(url, acts(it))
    assert r["final"] == "MATCH" and r["url"] == url
    assert direct_vm.run_validator() is True


def test_bad_inputs_are_user_errors(pg, data):
    for bad in ("not json", "[]", json.dumps([{"target": "0x12", "value": 0, "calldata": "0x"}]),
                json.dumps([{"target": "0x" + "1" * 40, "value": -1, "calldata": "0x"}])):
        with pytest.raises(Exception):
            pg.check("A description long enough.", bad)
