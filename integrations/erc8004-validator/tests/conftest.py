"""Shared helpers. Contract tests use gltest direct mode: the real GenVM Python SDK (v0.2.16)
in-process, with the model mocked by regex. Everything here runs offline."""
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT.parents[1]
for p in (ROOT, ROOT / "src", ROOT / "relayer", ROOT.parent / "glshield", KIT / "research" / "comparator-greyboxing"):
    sys.path.insert(0, str(p))

GENVM_VERSION = os.environ.get("GENVM_VERSION") or "v0.2.16"
CASES = json.loads((ROOT / "data" / "cases.json").read_text())["cases"]
BY_ID = {c["id"]: c for c in CASES}


def req_text(cid):
    return (ROOT / BY_ID[cid]["request_file"]).read_bytes().decode("utf-8")


@pytest.fixture
def direct_deploy(direct_deploy):
    def _deploy(contract_path, *args, sdk_version=None, **kwargs):
        return direct_deploy(contract_path, *args, sdk_version=sdk_version or GENVM_VERSION, **kwargs)
    return _deploy


# ---------------------------------------------------------------- synthetic studionet records

def _uleb(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def genvm_encode(v) -> bytes:
    """GenVM calldata for the value kinds used here (genlayer_py/abi/calldata, re-written for tests)."""
    if v is None:
        return _uleb(0)
    if v is True:
        return _uleb(16)
    if v is False:
        return _uleb(8)
    if isinstance(v, int):
        return _uleb((v << 3) | 1) if v >= 0 else _uleb(((-v - 1) << 3) | 2)
    if isinstance(v, (bytes, bytearray)):
        return _uleb((len(v) << 3) | 3) + bytes(v)
    if isinstance(v, str):
        b = v.encode("utf-8")
        return _uleb((len(b) << 3) | 4) + b
    if isinstance(v, list):
        return _uleb((len(v) << 3) | 5) + b"".join(genvm_encode(x) for x in v)
    if isinstance(v, dict):
        out = _uleb((len(v) << 3) | 6)
        for k in sorted(v):
            kb = k.encode("utf-8")
            out += _uleb(len(kb)) + kb + genvm_encode(v[k])
        return out
    raise TypeError(type(v))


def fake_record(request_text, request_hash, result_text, status="FINALIZED", result_name="MAJORITY_AGREE",
                to="0x00000000000000000000000000000000000000e8", tx="0x" + "77" * 32):
    """A studionet eth_getTransactionByHash record, reduced to the fields relay.py reads."""
    import base64
    return {"hash": tx, "status": status, "result_name": result_name, "to_address": to,
            "data": {"calldata": base64.b64encode(genvm_encode({"": "validate", "args": [request_text, request_hash]})).decode()},
            "consensus_data": {"leader_receipt": [{"result": base64.b64encode(b"\x00" + genvm_encode(result_text)).decode()}]}}


def offline_result(case, labels=None):
    """What validate() returns for a case when the model answers `labels` (default: the hand labels),
    computed with the library alone (no GenVM)."""
    import ercval as E
    req = E.ev_parse_request(req_text(case["id"]))
    prep = E.ev_prepare(req)
    lab = labels if labels is not None else case["hand_labels"]
    judged = None
    if prep["code_ok"]:
        judged = {"status": "OK", "labels": lab, "digest": "0" * 16, "removed": 0, "flags": []}
    scored = E.ev_score(prep, judged)
    ev = E.ev_canon(E.ev_evidence(req, case["request_hash"], prep, judged, scored))
    from eth_hash.auto import keccak
    payload = {"requestHash": case["request_hash"], "agentId": str(req["agentId"]),
               "validatorAddress": req["validatorAddress"].lower(), "response": scored["response"],
               "responseURI": E.ev_response_uri("studionet", "0x00000000000000000000000000000000000000e8", case["request_hash"]),
               "responseHash": "0x" + keccak(ev.encode()).hex(), "tag": E.ev_tag(prep["type"]), "verdict": scored["verdict"]}
    import json as _j
    return _j.dumps({"response": payload, "evidence": ev}, sort_keys=True)
