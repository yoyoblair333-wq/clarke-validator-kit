#!/usr/bin/env python3
"""Build the inputs the live run sends (data/payloads.json) and the offline work table
(data/offline_cost.json).

    python scripts/payloads.py            # payloads (deterministic; SLH-DSA-128s signing takes ~10 s)
    python scripts/payloads.py --offline  # hash-call counts + CPython timings for every parameter set

Every payload is a VALID signature plus a tampered copy (one byte of the signature flipped
in the middle) that must be rejected. Sources of the signatures:
    ecdsa-k1        pqv_sign.ecdsa_sign with a fixed PUBLIC test key (sha256 of a label; holds nothing)
    lamport, wots   pqv_sign with fixed public seeds (one-time keys used once each)
    xmss            Botan xmss_verify.vec cases (SHA2_10_256, SHA2_20_256)
    slh             pqv_sign.slh_sign (byte-exact against NIST ACVP sigGen; see tests)
    mldsa           NIST ACVP ML-DSA-sigVer valid cases (pure, with their context string)
No private key that controls anything is created here.
"""
import base64
import gzip
import hashlib
import json
import os
import platform
import statistics
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
import pqv  # noqa: E402
import pqv_sign  # noqa: E402

DATA = os.path.join(ROOT, "data")
MSG = b"genlayer:verdict-attestation:v1|tx=0x6a1f..c3|outcome=YES|round=0"
E = lambda x: base64.b64encode(x).decode()  # noqa: E731
D = base64.b64decode


def _vec(name):
    with gzip.open(os.path.join(DATA, "vectors", name), "rt") as f:
        return json.load(f)["cases"]


def tamper(sig):
    s = bytearray(sig)
    s[len(s) // 2] ^= 0x01
    return bytes(s)


def build():
    out = []

    def add(cid, scheme, param, pk, msg, sig, ctx=b"", source=""):
        out.append({"id": cid, "scheme": scheme, "param": param, "pk": E(pk), "msg": E(msg), "ctx": E(ctx),
                    "sig": E(sig), "sig_tampered": E(tamper(sig)), "source": source,
                    "pk_bytes": len(pk), "sig_bytes": len(sig), "msg_bytes": len(msg), "ctx_bytes": len(ctx)})

    priv = int.from_bytes(hashlib.sha256(b"pq-verify-cost public ECDSA test key").digest(), "big") % pqv._N
    h = pqv.keccak256(MSG)
    add("ecdsa-k1", "ecdsa-k1", "", pqv_sign.ecdsa_address(priv), h, pqv_sign.ecdsa_sign(priv, h),
        source="pqv_sign.ecdsa_sign, public test key; msg = keccak256(message)")
    sk, pk = pqv_sign.lamport_keygen(b"pq-verify-cost lamport seed")
    add("lamport-sha256", "lamport", "", pk, MSG, pqv_sign.lamport_sign(sk, MSG), source="pqv_sign.lamport_sign")
    sks, seed = hashlib.sha256(b"pq-verify-cost wots sk").digest(), hashlib.sha256(b"pq-verify-cost wots seed").digest()
    pk = pqv_sign.wots_keygen(1, sks, seed)
    add("wots-sha2-256", "wots", "", pk, MSG, pqv_sign.wots_sign(1, sks, pk, MSG),
        source="pqv_sign.wots_sign (XMSS-SHA2_10_256 hash functions, w = 16)")
    for params, cid in (("SHA2_10_256", "xmss-sha2-10-256"), ("SHA2_20_256", "xmss-sha2-20-256")):
        c = next(c for c in _vec("xmss_botan.json.gz") if c["params"] == params and c["valid"] and D(c["msg"]))
        add(cid, "xmss", "", D(c["pk"]), D(c["msg"]), D(c["sig"]), source="Botan xmss_verify.vec " + params)
    for name, cid in (("SLH-DSA-SHA2-128s", "slh-sha2-128s"), ("SLH-DSA-SHA2-128f", "slh-sha2-128f"),
                      ("SLH-DSA-SHAKE-128s", "slh-shake-128s")):
        n = pqv.SlhParams(name).n
        lab = name.encode()
        sk, pk = pqv_sign.slh_keygen(name, hashlib.sha256(lab + b"sk").digest()[:n],
                                     hashlib.sha256(lab + b"prf").digest()[:n], hashlib.sha256(lab + b"seed").digest()[:n])
        add(cid, "slh", name, pk, MSG, pqv_sign.slh_sign(name, sk, MSG), source="pqv_sign.slh_sign (deterministic)")
    for name in ("ML-DSA-44", "ML-DSA-65", "ML-DSA-87"):
        c = next(c for c in _vec("mldsa_acvp_sigver.json.gz")
                 if c["params"] == name and c["interface"] == "external" and c["valid"])
        add("mldsa-" + name[-2:], "mldsa", name, D(c["pk"]), D(c["message"]), D(c["sig"]), D(c.get("context", "")),
            source=f"NIST ACVP ML-DSA-sigVer tg{c['tg']} tc{c['tc']}")
    for p in out:
        args = [D(p[k]) for k in ("pk", "msg", "sig", "ctx")]
        pqv.reset_counter()
        ok = pqv.verify(p["scheme"], p["param"], args[0], args[1], args[2], args[3])
        p["hash_calls"] = pqv.COUNTER[0]
        bad = pqv.verify(p["scheme"], p["param"], args[0], args[1], D(p["sig_tampered"]), args[3])
        assert ok and not bad, p["id"]
    json.dump({"message": MSG.decode(), "cases": out}, open(os.path.join(DATA, "payloads.json"), "w"), indent=1)
    print(len(out), "payloads")


def _time(fn, reps):
    ts = []
    for _ in range(reps):
        t = time.perf_counter()
        fn()
        ts.append(time.perf_counter() - t)
    return statistics.median(ts)


def offline():
    """Deterministic work units (hash calls) for EVERY parameter set + native CPython timing."""
    rows = []
    xm = [c for c in _vec("xmss_botan.json.gz") if c["valid"]]
    seen = set()
    for c in xm:
        if c["params"] in seen:
            continue
        seen.add(c["params"])
        pk, m, s = D(c["pk"]), D(c["msg"]), D(c["sig"])
        pqv.reset_counter()
        assert pqv.xmss_verify(pk, m, s)
        rows.append({"scheme": "xmss", "param": c["params"], "pk_bytes": len(pk), "sig_bytes": len(s),
                     "hash_calls": pqv.COUNTER[0], "cpython_ms": 1000 * _time(lambda: pqv.xmss_verify(pk, m, s), 15)})
    sl = [c for c in _vec("slh_acvp_sigver.json.gz") if c["valid"] and c["interface"] == "external"]
    seen = set()
    for c in sl:
        if c["params"] in seen:
            continue
        seen.add(c["params"])
        pk, m, s, x = D(c["pk"]), D(c["message"]), D(c["sig"]), D(c.get("context", ""))
        pqv.reset_counter()
        assert pqv.slh_verify(c["params"], pk, m, s, x)
        rows.append({"scheme": "slh", "param": c["params"], "pk_bytes": len(pk), "sig_bytes": len(s),
                     "hash_calls": pqv.COUNTER[0],
                     "cpython_ms": 1000 * _time(lambda: pqv.slh_verify(c["params"], pk, m, s, x), 9)})
    for c in _vec("mldsa_acvp_sigver.json.gz"):
        if not (c["valid"] and c["interface"] == "external"):
            continue
        pk, m, s, x = D(c["pk"]), D(c["message"]), D(c["sig"]), D(c.get("context", ""))
        pqv.reset_counter()
        assert pqv.mldsa_verify(c["params"], pk, m, s, x)
        rows.append({"scheme": "mldsa", "param": c["params"], "pk_bytes": len(pk), "sig_bytes": len(s),
                     "hash_calls": pqv.COUNTER[0],
                     "cpython_ms": 1000 * _time(lambda: pqv.mldsa_verify(c["params"], pk, m, s, x), 15)})
    pl = json.load(open(os.path.join(DATA, "payloads.json")))["cases"]
    for p in pl:
        if p["scheme"] in ("ecdsa-k1", "lamport", "wots"):
            a = [D(p[k]) for k in ("pk", "msg", "sig", "ctx")]
            rows.append({"scheme": p["scheme"], "param": p["id"], "pk_bytes": p["pk_bytes"], "sig_bytes": p["sig_bytes"],
                         "hash_calls": p["hash_calls"],
                         "cpython_ms": 1000 * _time(lambda: pqv.verify(p["scheme"], p["param"], *a), 25)})
    for r in rows:
        r["cpython_ms"] = round(r["cpython_ms"], 3)
    meta = {"python": platform.python_version(), "machine": platform.machine(), "shake": pqv.shake_backend(),
            "note": "cpython_ms is native CPython on the machine that ran this script: machine-dependent. "
                    "hash_calls is deterministic and machine-independent."}
    json.dump({"meta": meta, "rows": rows}, open(os.path.join(DATA, "offline_cost.json"), "w"), indent=1)
    print(len(rows), "offline rows")


if __name__ == "__main__":
    offline() if "--offline" in sys.argv else build()
