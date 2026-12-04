#!/usr/bin/env python3
"""Relayer: GenLayer verdict -> ERC-8004 validationResponse calldata. Sends nothing anywhere.

    python relayer/relay.py RAW_TX.json REQUEST.json [--contract 0x..] [--registry 0x..]

RAW_TX.json is a studionet eth_getTransactionByHash record of an ERC8004Validator.validate call;
REQUEST.json is the request document whose keccak256 is the requestHash. The relayer refuses unless:

  1. the transaction is FINALIZED and its result is MAJORITY_AGREE (hard finality: no appeal left);
  2. it called `validate` on the expected contract (when --contract is given);
  3. keccak256(request bytes) == the payload's requestHash, and the same hash went into the call;
  4. keccak256(evidence bytes) == responseHash, and the evidence's response, tag and requestHash equal
     the payload's;
  5. the response is an integer 0..100 (a NO_VERDICT record is never relayed).

Then it ABI-encodes validationResponse(bytes32,uint8,string,bytes32,string) with relayer/abienc.py
and, when eth_abi is installed, encodes it again with eth_abi and refuses on any byte difference.
The output names the address that must send it (the request's validatorAddress, which ERC-8004
requires to be msg.sender) and carries no signature: signing and sending are the operator's job.
"""
import argparse
import base64
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import abienc  # noqa: E402
from eth_hash.auto import keccak  # noqa: E402

RESPONSE_SIG = "validationResponse(bytes32,uint8,string,bytes32,string)"
REQUEST_SIG = "validationRequest(address,uint256,string,bytes32)"


class Refused(Exception):
    pass


def _uleb(b, i):
    v = s = 0
    while True:
        x = b[i]
        i += 1
        v |= (x & 0x7F) << s
        s += 7
        if not x & 0x80:
            return v, i


def genvm_value(b: bytes, i: int = 0):
    """Decode one GenVM calldata value (the subset validate's arguments and result use)."""
    v, i = _uleb(b, i)
    kind = v & 7
    if kind == 0:                       # special: null/true/false (low bits), or address
        if v == 0:
            return None, i
        if v == 8:
            return False, i
        if v == 16:
            return True, i
        if v == 24:
            return "0x" + b[i:i + 20].hex(), i + 20
        raise Refused("genvm special %d" % v)
    if kind == 1:
        return v >> 3, i
    if kind == 2:
        return -(v >> 3) - 1, i
    if kind == 3:
        n = v >> 3
        return b[i:i + n], i + n
    if kind == 4:
        n = v >> 3
        return b[i:i + n].decode("utf-8"), i + n
    if kind == 5:
        out = []
        for _ in range(v >> 3):
            x, i = genvm_value(b, i)
            out.append(x)
        return out, i
    if kind == 6:
        out = {}
        for _ in range(v >> 3):
            n, i = _uleb(b, i)
            k = b[i:i + n].decode("utf-8")
            i += n
            out[k], i = genvm_value(b, i)
        return out, i
    raise Refused("genvm kind %d" % kind)


def leader_result(rec: dict):
    lr = rec["consensus_data"]["leader_receipt"]
    lr = lr[0] if isinstance(lr, list) else lr
    raw = base64.b64decode(lr["result"])
    if raw[:1] != b"\x00":
        raise Refused("the leader's execution did not return (kind byte %r)" % raw[:1])
    return genvm_value(raw, 1)[0]


def call_args(rec: dict):
    """(method, args) of the transaction's own calldata: GenVM map {"": method, "args": [...]}."""
    cd = base64.b64decode(rec["data"]["calldata"])
    v = genvm_value(cd, 0)[0]
    return v.get(""), v.get("args")


def build(rec: dict, request_bytes: bytes, contract: str = None, registry: str = None) -> dict:
    if rec.get("status") != "FINALIZED":
        raise Refused("not FINALIZED (status %s): ERC-8004 consumers would read a soft verdict" % rec.get("status"))
    if rec.get("result_name") not in ("MAJORITY_AGREE", "AGREE"):
        raise Refused("consensus result %s" % rec.get("result_name"))
    to = str(rec.get("to_address") or rec.get("recipient") or "").lower()
    if contract and to != contract.lower():
        raise Refused("transaction went to %s, not the validator contract" % to)
    method, args = call_args(rec)
    if method != "validate":
        raise Refused("not a validate call")
    rh = "0x" + keccak(request_bytes).hex()
    if args[1] != rh or args[0].encode("utf-8") != request_bytes:
        raise Refused("the transaction validated other request bytes")
    out = json.loads(leader_result(rec))
    p, ev_text = out["response"], out["evidence"]
    if p["requestHash"] != rh:
        raise Refused("payload requestHash differs")
    if "0x" + keccak(ev_text.encode("utf-8")).hex() != p["responseHash"]:
        raise Refused("responseHash is not keccak256 of the evidence")
    ev = json.loads(ev_text)
    if (ev["response"], ev["tag"], ev["requestHash"]) != (p["response"], p["tag"], rh):
        raise Refused("evidence and payload disagree")
    r = p["response"]
    if isinstance(r, bool) or not isinstance(r, int) or not 0 <= r <= 100:
        raise Refused("no relayable response (%s)" % p.get("verdict"))
    values = [rh, r, p["responseURI"], p["responseHash"], p["tag"]]
    data = abienc.calldata(RESPONSE_SIG, values)
    cross = None
    try:
        import eth_abi
        theirs = abienc.selector(RESPONSE_SIG) + eth_abi.encode(
            ["bytes32", "uint8", "string", "bytes32", "string"],
            [bytes.fromhex(rh[2:]), r, p["responseURI"], bytes.fromhex(p["responseHash"][2:]), p["tag"]])
        if theirs != data:
            raise Refused("abienc and eth_abi disagree")
        cross = "eth_abi %s: identical" % getattr(eth_abi, "__version__", "?")
    except ImportError:
        pass
    return {
        "function": RESPONSE_SIG,
        "selector": "0x" + abienc.selector(RESPONSE_SIG).hex(),
        "to": registry,
        "from_must_be": p["validatorAddress"],
        "args": {"requestHash": rh, "response": r, "responseURI": p["responseURI"],
                 "responseHash": p["responseHash"], "tag": p["tag"]},
        "data": "0x" + data.hex(),
        "genlayer": {"tx": rec.get("hash"), "status": rec["status"], "result": rec["result_name"],
                     "contract": to, "agentId": p["agentId"]},
        "cross_check": cross,
    }


def request_calldata(validator: str, agent_id: int, request_uri: str, request_hash: str) -> bytes:
    """The agent side, for the local simulation: validationRequest(...) calldata."""
    return abienc.calldata(REQUEST_SIG, [validator, agent_id, request_uri, request_hash])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("raw_tx")
    ap.add_argument("request")
    ap.add_argument("--contract")
    ap.add_argument("--registry")
    a = ap.parse_args()
    try:
        out = build(json.load(open(a.raw_tx)), open(a.request, "rb").read(), a.contract, a.registry)
    except Refused as e:
        print(json.dumps({"refused": str(e)}))
        sys.exit(2)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
