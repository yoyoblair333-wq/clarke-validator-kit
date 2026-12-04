#!/usr/bin/env python3
"""Cross-check the live payloads against independent implementations, where available:
    ../pq-key-registry/pqreg      (a sibling kit study's own pure-Python ML-DSA / SLH-DSA, separate code)
    eth_keys                      (secp256k1 recovery, the library behind eth_account), if installed
Writes data/crosscheck.json. Optional: anything missing is recorded as "not available".
"""
import base64
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = base64.b64decode


def main():
    pay = json.load(open(os.path.join(ROOT, "data", "payloads.json")))["cases"]
    out = {}
    sib = os.path.join(os.path.dirname(ROOT), "pq-key-registry")
    try:
        sys.path.insert(0, sib)
        import pqreg  # noqa: E402
        res = {}
        for p in pay:
            if p["scheme"] not in ("slh", "mldsa"):
                continue
            f = pqreg.slh_verify if p["scheme"] == "slh" else pqreg.mldsa_verify
            a = [D(p[k]) for k in ("pk", "msg")]
            res[p["id"]] = {"valid": f(p["param"], a[0], a[1], D(p["sig"]), D(p["ctx"])),
                            "tampered": f(p["param"], a[0], a[1], D(p["sig_tampered"]), D(p["ctx"]))}
        out["pq-key-registry/pqreg"] = res
    except Exception as e:  # noqa: BLE001
        out["pq-key-registry/pqreg"] = "not available: " + str(e)[:100]
    try:
        from eth_keys import keys
        p = next(x for x in pay if x["scheme"] == "ecdsa-k1")
        s = bytearray(D(p["sig"]))
        s[64] -= 27
        pub = keys.Signature(bytes(s)).recover_public_key_from_msg_hash(D(p["msg"]))
        out["eth_keys"] = {"ecdsa-k1": pub.to_canonical_address() == D(p["pk"])}
    except Exception as e:  # noqa: BLE001
        out["eth_keys"] = "not available: " + str(e)[:100]
    json.dump(out, open(os.path.join(ROOT, "data", "crosscheck.json"), "w"), indent=1, sort_keys=True)
    print(json.dumps(out))


if __name__ == "__main__":
    main()
