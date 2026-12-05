#!/usr/bin/env python3
"""Cross-verify every production co-signature with an independent LMS library (pyhsslms).

    pip install --target /some/dir pyhsslms==2.0.1
    PYTHONPATH=/some/dir python3 scripts/crosscheck_pyhsslms.py

Why: no published test vector covers the production parameter set (LMS_SHA256_M24_H10 with
LMOTS_SHA256_N24_W8). RFC 8554 Appendix F uses n = 32, and the NIST ACVP LMS samples use
N24 with W1 and W2 only. So besides the vectors, the actual production signatures are checked
by a third-party implementation that shares no code with qdv/, the contract or verify.py.

Reads data/onchain_records.json, data/reuse_test/onchain_records.json and data/cosigs/
(not data/bundles/, so it can run before scripts/analyze.py). Writes
data/pyhsslms_crosscheck.json. Does not import qdv/.
"""
import hashlib, importlib.metadata as md, json, os, sys

from pyhsslms.pyhsslms import LmsPublicKey

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
PREFIX = b"GLQDV/v2/verdict-receipt\x00"


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def ok(pub, msg, sig):
    try:
        return bool(LmsPublicKey.deserialize(pub).verify(msg, sig))
    except Exception:
        return False


def main():
    res = {"library": "pyhsslms " + md.version("pyhsslms"), "checked": [], "tampered_rejected": None}
    for rec_path, prefix in (("onchain_records.json", ""), (os.path.join("reuse_test", "onchain_records.json"), "rt-")):
        onc = json.load(open(os.path.join(DATA, rec_path)))
        for vid, rec in onc["verdicts"].items():
            mode = (rec.get("cosig") or {}).get("mode")
            if not mode:
                continue
            job = prefix + ("attach_" if mode == "verified" else "anchor_") + vid
            meta = json.load(open(os.path.join(DATA, "cosigs", job + ".hex.json")))
            msg = PREFIX + canon(rec["body"])
            for c in meta["cosigs"]:
                res["checked"].append({"verdict": vid, "mode": mode, "index": c["index"],
                                       "sig_sha256": hashlib.sha256(bytes.fromhex(c["sig"])).hexdigest(),
                                       "valid": ok(bytes.fromhex(c["pub"]), msg, bytes.fromhex(c["sig"]))})
    t = json.load(open(os.path.join(DATA, "cosigs", "neg-tampered-sig_v-10.hex.json")))
    msg = PREFIX + canon(t["signed_body"])
    res["tampered_rejected"] = not ok(bytes.fromhex(t["cosigs"][1]["pub"]), msg, bytes.fromhex(t["cosigs"][1]["sig"]))
    n = len(res["checked"])
    good = sum(c["valid"] for c in res["checked"])
    res["result"] = f"{good} of {n} co-signatures valid; tampered signature rejected: {res['tampered_rejected']}"
    json.dump(res, open(os.path.join(DATA, "pyhsslms_crosscheck.json"), "w"), indent=1)
    print(res["result"])
    sys.exit(0 if good == n and res["tampered_rejected"] else 1)


if __name__ == "__main__":
    main()
