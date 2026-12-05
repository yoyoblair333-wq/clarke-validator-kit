#!/usr/bin/env python3
"""ERC-8004 adapter: turn PQAgentRegistry's final state into records an ERC-8004 consumer reads.

For every agent, from the erc8004_status view (read after all transactions were FINALIZED):
  * validationRequest(validator, agentId, requestURI, requestHash)  - filed ONCE by the agent's owner;
    requestURI is a data: URI of the fixed status-request document, requestHash its keccak256.
  * validationResponse(requestHash, response, responseURI, responseHash, tag)  - sent by the
    validator address; response 0..100 from the status table; responseHash = keccak256(status doc).
  * giveFeedback(agentId, value, valueDecimals, tag1, tag2, endpoint, feedbackURI, feedbackHash)  -
    Reputation Registry: tag1 "pq-identity", tag2 the status; value = response, 0 decimals.
For every court verdict: a giveFeedback record with tag1 "pq-court", tag2 "<kind>:<verdict>",
value 100 for CONFIRMED/UPHELD/CONTROL_CONFIRMED and 0 otherwise, feedbackHash = keccak256(dispute record).

ABI encoding reuses integrations/erc8004-validator/relayer/abienc.py; int128 (giveFeedback's value)
is encoded here as its 256-bit two's complement word, which is what the ABI specifies. Every
calldata is cross-checked against eth_abi. Nothing is sent anywhere: no public ERC-8004 Validation
Registry is deployed (see the sibling's README), and this folder has no EVM chain.

    python3 adapter/erc8004_adapter.py   ->  data/erc8004/records.json
"""
import base64
import json
import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "erc8004-validator" / "relayer"))
import abienc  # noqa: E402  (sibling)
from eth_hash.auto import keccak  # noqa: E402

REQUEST_SIG = "validationRequest(address,uint256,string,bytes32)"
RESPONSE_SIG = "validationResponse(bytes32,uint8,string,bytes32,string)"
FEEDBACK_SIG = "giveFeedback(uint256,int128,uint8,string,string,string,string,bytes32)"
COURT_VALUE = {"CONFIRMED": 100, "UPHELD": 100, "CONTROL_CONFIRMED": 100}


def int128_word(v: int) -> int:
    if isinstance(v, bool) or not isinstance(v, int) or not -2 ** 127 <= v < 2 ** 127:
        raise abienc.AbiError("int128 out of range")
    return v % 2 ** 256


def feedback_calldata(values) -> bytes:
    v = list(values)
    v[1] = int128_word(v[1])
    types = abienc.arg_types(FEEDBACK_SIG)
    types[1] = "uint256"          # same 32-byte word once two's complement is applied
    return abienc.selector(FEEDBACK_SIG) + abienc.encode(types, v)


def cross_check(sig, values, data: bytes) -> bool:
    import eth_abi
    types = abienc.arg_types(sig)
    conv = [bytes.fromhex(x[2:]) if t == "bytes32" else x for t, x in zip(types, values)]
    return abienc.selector(sig) + eth_abi.encode(types, conv) == data


def build(reads: dict, validator: str) -> dict:
    out = {"validator": validator, "contract": reads["contract"], "agents": {}, "court": []}
    for aid, raw in sorted(reads["erc8004"].items(), key=lambda kv: int(kv[0])):
        s = json.loads(raw)
        assert "0x" + keccak(s["requestDoc"].encode()).hex() == s["requestHash"]
        assert "0x" + keccak(s["statusDoc"].encode()).hex() == s["responseHash"]
        uri = "data:application/json;base64," + base64.b64encode(s["requestDoc"].encode()).decode()
        req = [validator, int(aid), uri, s["requestHash"]]
        resp = [s["requestHash"], s["response"], s["responseURI"], s["responseHash"], s["tag"]]
        fb = [int(aid), s["response"], 0, "pq-identity", s["status"], "", s["responseURI"], s["responseHash"]]
        rec = {"status": s["status"], "response": s["response"],
               "validationRequest": {"args": req, "calldata": "0x" + abienc.calldata(REQUEST_SIG, req).hex()},
               "validationResponse": {"args": resp, "calldata": "0x" + abienc.calldata(RESPONSE_SIG, resp).hex()},
               "giveFeedback": {"args": fb, "calldata": "0x" + feedback_calldata(fb).hex()}}
        rec["eth_abi_equal"] = all(cross_check(sig, rec[k]["args"], bytes.fromhex(rec[k]["calldata"][2:]))
                                   for sig, k in ((REQUEST_SIG, "validationRequest"), (RESPONSE_SIG, "validationResponse"),
                                                  (FEEDBACK_SIG, "giveFeedback")))
        out["agents"][aid] = rec
    for raw in reads["disputes"]:
        d = json.loads(raw)
        h = "0x" + keccak(raw.encode()).hex()
        uri = "genlayer://studionet/%s/get_dispute/%d" % (reads["contract"].lower(), d["dispute_id"])
        fb = [d["agentId"], COURT_VALUE.get(d["verdict"], 0), 0, "pq-court", "%s:%s" % (d["kind"], d["verdict"]), "", uri, h]
        cd = feedback_calldata(fb)
        out["court"].append({"dispute_id": d["dispute_id"], "args": fb, "calldata": "0x" + cd.hex(),
                             "eth_abi_equal": cross_check(FEEDBACK_SIG, fb, cd)})
    return out


def main():
    reads = json.load(open(ROOT / "data" / "outputs" / "genlayer" / "reads.json"))
    validator = reads["contract"].lower()     # stand-in validatorAddress: a forwarder for this registry (Limits)
    out = build(reads, validator)
    os.makedirs(ROOT / "data" / "erc8004", exist_ok=True)
    with open(ROOT / "data" / "erc8004" / "records.json", "w") as f:
        json.dump(out, f, indent=1, sort_keys=True)
    n = len(out["agents"]) * 3 + len(out["court"])
    ok = sum(r["eth_abi_equal"] for r in out["agents"].values()) * 3 + sum(c["eth_abi_equal"] for c in out["court"])
    print("erc8004 records: %d calldata, %d equal to eth_abi" % (n, ok))


if __name__ == "__main__":
    main()
