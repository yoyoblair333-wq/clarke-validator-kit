"""Verdicts (SPEC.md sections 7 and 8) and a small JSON-RPC client. Standard library only."""
import base64
import hashlib
import json
import time
import urllib.error
import urllib.request

from . import calldata
from .canon import gs_canon, gs_compare
from .keccak import to_checksum

SCHEME = "glsourcify/1"
STUDIONET = "https://studio.genlayer.com/api"


class RpcError(RuntimeError):
    def __init__(self, code, message):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


def rpc(url, method, params, tries=6, timeout=60):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    last = None
    for attempt in range(tries):
        req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json",
                                                               "User-Agent": "glsourcify/1"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                doc = json.load(r)
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (429, 502, 503, 504):
                time.sleep(5 * (attempt + 1))
                continue
            raise
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            last = e
            time.sleep(5 * (attempt + 1))
            continue
        if "error" in doc:
            err = doc["error"] or {}
            if err.get("code") == -32029:
                time.sleep(10 * (attempt + 1))
                continue
            raise RpcError(err.get("code"), str(err.get("message")))
        return doc.get("result")
    raise RuntimeError(f"{method}: no answer after {tries} tries ({last})")


def fetch_code(url, address):
    """-> bytes, or None if the node says there is no contract at the address."""
    try:
        res = rpc(url, "gen_getContractCode", [to_checksum(address)])  # Studio matches addresses case-sensitively
    except RpcError as e:
        if "not found" in e.message.lower() or "not deployed" in e.message.lower():
            return None
        raise
    if res is None:
        return None
    return base64.b64decode(res, validate=True)


def verdict_digest(v):
    body = {k: x for k, x in v.items() if k != "verdict_sha256"}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()


def build_verdict(chain_id, address, onchain, claimed, deploy=None, constructor_claim=None):
    """Pure function: everything the verdict depends on is an argument.

    onchain: bytes or None (no contract). deploy: None or a dict with keys hash, type, to_address,
    contract_code (bytes) and calldata (bytes)."""
    v = {"scheme": SCHEME, "chain_id": chain_id, "address": address.lower(),
         "deploy_tx": deploy["hash"] if deploy else None}
    if onchain is None:
        v.update({"source_match": "NOT_FOUND", "onchain_sha256": None, "claimed_sha256": hashlib.sha256(claimed).hexdigest(),
                  "onchain_kind": None, "claimed_kind": None, "onchain_canon_sha256": None,
                  "claimed_canon_sha256": gs_canon(claimed)[0]["canon_sha256"], "reasons": ["NO_CODE"], "warnings": [],
                  "deploy_code": "NOT_CHECKED", "constructor": "NOT_CHECKED", "constructor_onchain": None, "verified": False})
        v["verdict_sha256"] = verdict_digest(v)
        return v
    v.update(gs_compare(onchain, claimed))
    v["deploy_code"] = "NOT_CHECKED"
    v["constructor"] = "NOT_CHECKED"
    v["constructor_onchain"] = None
    if deploy is not None:
        if deploy.get("type") != 1 or str(deploy.get("to_address", "")).lower() != address.lower():
            v["deploy_code"] = "NOT_A_DEPLOY_OF_THIS_ADDRESS"
            v["constructor"] = "NO_MATCH" if constructor_claim is not None else "NOT_CHECKED"
        else:
            same = hashlib.sha256(deploy["contract_code"]).hexdigest() == v["onchain_sha256"]
            v["deploy_code"] = "SAME" if same else "CHANGED"
            try:
                ctor = calldata.constructor_from_calldata(deploy["calldata"])
                v["constructor_onchain"] = calldata.normalize_typed(ctor)
            except calldata.CalldataError:
                ctor = None
                v["constructor_onchain"] = "UNDECODABLE"
            if constructor_claim is not None:
                want = calldata.constructor_from_claim(constructor_claim)
                ok = ctor is not None and calldata.canonical_json(ctor) == calldata.canonical_json(want)
                v["constructor"] = "MATCH" if ok else "NO_MATCH"
    v["verified"] = v["source_match"] in ("EXACT", "EQUIVALENT") and v["constructor"] != "NO_MATCH"
    v["verdict_sha256"] = verdict_digest(v)
    return v


def fetch_deploy(url, tx_hash):
    t = rpc(url, "eth_getTransactionByHash", [tx_hash]) or {}
    data = t.get("data") or {}
    code = data.get("contract_code")
    cd = data.get("calldata")
    return {"hash": tx_hash, "type": t.get("type"), "to_address": t.get("to_address"),
            "contract_code": base64.b64decode(code) if isinstance(code, str) else b"",
            "calldata": base64.b64decode(cd) if isinstance(cd, str) else b""}


def verify(url, address, claimed, deploy_tx=None, constructor_claim=None):
    """Read the chain and return (verdict, evidence). evidence holds the raw bytes read."""
    chain_id = int(rpc(url, "eth_chainId", []), 16)
    onchain = fetch_code(url, address)
    deploy = fetch_deploy(url, deploy_tx) if deploy_tx else None
    v = build_verdict(chain_id, address, onchain, claimed, deploy, constructor_claim)
    ev = {"onchain_b64": base64.b64encode(onchain).decode() if onchain is not None else None,
          "deploy": None if deploy is None else {
              "hash": deploy["hash"], "type": deploy["type"], "to_address": deploy["to_address"],
              "contract_code_b64": base64.b64encode(deploy["contract_code"]).decode(),
              "calldata_b64": base64.b64encode(deploy["calldata"]).decode()}}
    return v, ev
