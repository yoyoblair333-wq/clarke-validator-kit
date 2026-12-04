"""The ERC-8004 side on a throw-away anvil chain: every relayed calldata from the 18 cases is sent
byte for byte by the validator to the Foundry-built registry, and read back."""
import os
import shutil

import pytest

import evm_sim as S
import relay as R
from conftest import BY_ID, CASES, fake_record, offline_result, req_text

C = "0x00000000000000000000000000000000000000e8"
HAVE = shutil.which("anvil") or os.path.exists(os.path.expanduser("~/.foundry/bin/anvil"))


@pytest.fixture(scope="module")
def sim():
    if not HAVE:
        pytest.skip("anvil not installed")
    relays = {"cases": []}
    for c in CASES:
        rec = fake_record(req_text(c["id"]), c["request_hash"], offline_result(c))
        relays["cases"].append({"id": c["id"], "agent_id": c["agent_id"], "request_file": c["request_file"],
                                "request_hash": c["request_hash"], "relay": R.build(rec, req_text(c["id"]).encode(), C)})
    return relays, S.run(relays)


def test_every_response_lands_and_reads_back(sim):
    relays, out = sim
    assert out["chain_id"] == 31337 and len(out["cases"]) == len(CASES)
    for x, r in zip(relays["cases"], out["cases"]):
        a = x["relay"]["args"]
        assert r["response_tx"]["status"] == "0x1" and r["response_tx"]["input"] == x["relay"]["data"]
        assert r["request_uri_keccak_ok"]
        assert r["event_decoded"] == {"response": a["response"], "responseURI": a["responseURI"],
                                      "responseHash": a["responseHash"], "tag": a["tag"]}
        st = r["status_read"]
        assert (st["response"], st["responseHash"], st["tag"], st["agentId"]) == (a["response"], a["responseHash"], a["tag"], x["agent_id"])
        assert st["validatorAddress"].lower() == out["validator"].lower()


def test_probes_revert_with_the_reference_messages(sim):
    _, out = sim
    assert [p["reverted_with"] for p in out["probes"]] == [p["expected"] for p in out["probes"]]


def test_get_summary_averages_like_the_hand_key(sim):
    _, out = sim
    for s in out["summaries"]:
        if s["tag"]:
            want = [c["hand_response"] for c in CASES if c["agent_id"] == s["agent_id"]]
            assert s["count"] == len(want) and s["average"] == sum(want) // len(want)


def test_identity_registry_is_the_one_the_requests_name(sim):
    import json
    from conftest import ROOT
    want = json.loads((ROOT / "data" / "cases.json").read_text())["identity_registry"].lower()
    _, out = sim
    assert out["identity_registry"].lower() == want
    assert out["validator"].lower() == json.loads((ROOT / "data" / "cases.json").read_text())["validator"].lower()
