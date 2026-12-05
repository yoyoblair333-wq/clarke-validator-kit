"""Optional live mode: compare a network book with a chain RPC.

UNTESTED HERE: the build sandbox cannot reach the GenLayer chain RPC. Run it on a
validator host. Read-only JSON-RPC (eth_chainId, eth_call, eth_getCode); stdlib only.
"""
import json
import urllib.request

from .keccak import selector


def _rpc(url, method, params, headers=None):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = urllib.request.Request(url, data=body, headers={"content-type": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=20) as r:
        d = json.loads(r.read())
    if "error" in d:
        raise RuntimeError("%s: %s" % (method, d["error"]))
    return d["result"]


def _enc_string(s):
    b = s.encode()
    head = (32).to_bytes(32, "big") + len(b).to_bytes(32, "big")
    pad = b + b"\x00" * ((32 - len(b) % 32) % 32)
    return (head + pad).hex()


def live_check(url, dep, manifest=None, headers=None):
    out = []
    am = dep["book"]["AddressManager"]["address"]
    cid = int(_rpc(url, "eth_chainId", [], headers), 16)
    out.append({"check": "eth_chainId", "value": cid, "ok": cid == 4221})
    try:
        c = _rpc(url, "eth_call", [{"to": am, "data": selector("manifestCommitment()")}, "latest"], headers)
        rc = dep["readme"].get("commitment")
        out.append({"check": "manifestCommitment()", "value": c, "expected": rc and rc["value"],
                    "ok": (rc is None) or c.lower() == rc["value"].lower()})
    except Exception as e:  # noqa: BLE001
        out.append({"check": "manifestCommitment()", "error": str(e), "ok": False})
    keys = [e["key"] for e in (manifest or {}).get("entries", [])] or [k for k in dep["book"] if not k.endswith(("Implementation", "ProxyAdmin"))]
    for k in sorted(keys):
        try:
            r = _rpc(url, "eth_call", [{"to": am, "data": selector("getAddress(string)") + _enc_string(k)}, "latest"], headers)
            got = "0x" + r[-40:]
            exp = dep["book"].get(k, {}).get("address")
            out.append({"check": "getAddress(%s)" % k, "value": got, "expected": exp,
                        "ok": exp is None or got.lower() == exp.lower()})
        except Exception as e:  # noqa: BLE001
            out.append({"check": "getAddress(%s)" % k, "error": str(e), "ok": False})
    for k, rec in sorted(dep["book"].items()):
        try:
            code = _rpc(url, "eth_getCode", [rec["address"], "latest"], headers)
            out.append({"check": "eth_getCode(%s)" % k, "bytes": (len(code) - 2) // 2, "ok": len(code) > 2})
        except Exception as e:  # noqa: BLE001
            out.append({"check": "eth_getCode(%s)" % k, "error": str(e), "ok": False})
    return out
