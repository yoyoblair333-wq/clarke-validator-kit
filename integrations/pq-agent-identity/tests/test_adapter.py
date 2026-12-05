"""ERC-8004 calldata: the sibling's encoder plus local int128 handling, byte-equal to eth_abi."""
import random
import sys
import pathlib

import eth_abi
import pytest
from eth_utils import function_signature_to_4byte_selector

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "adapter"))
import erc8004_adapter as A  # noqa: E402


def eth(sig, vals):
    types = A.abienc.arg_types(sig)
    conv = [bytes.fromhex(v[2:]) if t == "bytes32" else v for t, v in zip(types, vals)]
    return function_signature_to_4byte_selector(sig) + eth_abi.encode(types, conv)


@pytest.mark.parametrize("seed", range(200))
def test_feedback_equals_eth_abi(seed):
    r = random.Random(seed)
    v = r.choice([0, 100, -1, -(2 ** 127), 2 ** 127 - 1, r.randint(-10 ** 30, 10 ** 30)])
    vals = [r.getrandbits(256), v, r.randint(0, 255), "pq-identity", "x" * r.randint(0, 70), "", "u" * r.randint(0, 40),
            "0x" + r.getrandbits(256).to_bytes(32, "big").hex()]
    assert A.feedback_calldata(vals) == eth(A.FEEDBACK_SIG, vals)


def test_int128_range():
    with pytest.raises(A.abienc.AbiError):
        A.int128_word(2 ** 127)
    with pytest.raises(A.abienc.AbiError):
        A.int128_word(True)


def test_selectors():
    for sig in (A.REQUEST_SIG, A.RESPONSE_SIG, A.FEEDBACK_SIG):
        assert A.abienc.selector(sig) == function_signature_to_4byte_selector(sig)


def test_build_from_fake_reads():
    import json
    from eth_hash.auto import keccak
    req = '{"agentId":1}'
    doc = '{"status":"PQ_BOUND"}'
    s = {"agentId": 1, "status": "PQ_BOUND", "response": 100, "tag": "pq-identity/v1", "requestDoc": req,
         "requestHash": "0x" + keccak(req.encode()).hex(), "statusDoc": doc, "responseHash": "0x" + keccak(doc.encode()).hex(),
         "responseURI": "genlayer://studionet/0xabc/erc8004_status/1"}
    d = json.dumps({"dispute_id": 0, "agentId": 1, "kind": "control", "verdict": "CONTROL_CONFIRMED"})
    out = A.build({"contract": "0x" + "cc" * 20, "erc8004": {"1": json.dumps(s)}, "disputes": [d]}, "0x" + "cc" * 20)
    assert out["agents"]["1"]["eth_abi_equal"] and out["court"][0]["eth_abi_equal"]
    assert out["court"][0]["args"][1] == 100
