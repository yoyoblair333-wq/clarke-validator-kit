#!/usr/bin/env python3
"""Sizes and timings: LMS (this study's code) against ML-DSA, SLH-DSA and ECDSA.

    PYTHONPATH=/tmp/qdv/pylib python3 scripts/bench.py      # writes data/bench.json, data/bench.csv

LMS rows use qdv/lms.py (pure Python, hashlib). Comparison rows use third-party PyPI
packages, installed into a scratch directory (sha256 of each wheel is recorded):
  ML-DSA  dilithium-py 1.5.1 (pure Python, FIPS 204)
  SLH-DSA slh-dsa 0.2.5 (Python, mypyc-compiled; FIPS 205). Before timing it, this script
          checks it against the NIST ACVP SLH-DSA sigVer sample vectors for the parameter
          sets it times (copied to data/vectors/acvp/slh-dsa-sigver-subset.json).
  ECDSA   eth_keys (the backend genlayer-py's eth_account uses), secp256k1.
Times are medians on this sandbox's CPU, single thread; they compare schemes in Python,
not production implementations. Sizes are exact.
"""
import csv, hashlib, importlib.metadata as md, json, os, platform, statistics, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from qdv import lms  # noqa: E402

DATA = os.path.join(ROOT, "data")
MSG = b"GLQDV/v1/verdict-receipt\x00" + b"x" * 400     # about the size of a receipt body


def med(fn, n):
    ts = []
    for _ in range(n):
        t = time.perf_counter()
        fn()
        ts.append(time.perf_counter() - t)
    return statistics.median(ts) * 1000


def contract_verifier():
    src = open(os.path.join(ROOT, "contracts", "pq_verdict_registry.py")).read()
    blk = src.split("# --- BEGIN PQ VERIFY")[1].split("# --- END PQ VERIFY ---")[0].split("\n", 1)[1]
    ns = {}
    exec("import hashlib, json\n" + blk, ns)
    return ns["pq_lms_verify"]


def bench_lms(rows):
    cv = contract_verifier()
    for lname in ("LMS_SHA256_M24_H5", "LMS_SHA256_M24_H10", "LMS_SHA256_M32_H5", "LMS_SHA256_M32_H10"):
        for w in (1, 2, 4, 8):
            lp = lms.LMS_BY_NAME[lname]
            oname = f"LMOTS_SHA256_N{lp.m}_W{w}"
            op = lms.OTS_BY_NAME[oname]
            key = lms.LmsPrivateKey.generate(lp.typecode, op.typecode)
            t = time.perf_counter()
            pub = key.public_key()
            kg = (time.perf_counter() - t) * 1000
            sig = key.sign(MSG)
            sign_ms = med(lambda: key.sign(MSG), 15)
            ver = med(lambda: lms.lms_verify(pub, MSG, sig), 30)
            ver_c = med(lambda: cv(pub, MSG, sig), 30)
            assert lms.lms_verify(pub, MSG, sig) and cv(pub, MSG, sig)
            rows.append({"family": "LMS (SP 800-208)", "scheme": f"{lname} / {oname}",
                         "implementation": "qdv/lms.py (this study)",
                         "public_key_bytes": len(pub), "signature_bytes": len(sig),
                         "signatures_per_key": 2 ** lp.h, "stateful": True,
                         "keygen_ms": round(kg, 1), "sign_ms": round(sign_ms, 2),
                         "verify_ms": round(ver, 3), "verify_ms_contract_code": round(ver_c, 3),
                         "verify_hash_calls_max": op.p * (2 ** w - 1) + 2 + lp.h,
                         "cnsa2_recommended": lp.m == 24})


def bench_mldsa(rows, info):
    try:
        from dilithium_py.ml_dsa import ML_DSA_44, ML_DSA_65, ML_DSA_87
    except ImportError:
        info["ml_dsa"] = "dilithium-py not installed; skipped"
        return
    info["ml_dsa"] = "dilithium-py " + md.version("dilithium-py")
    for name, alg in (("ML-DSA-44", ML_DSA_44), ("ML-DSA-65", ML_DSA_65), ("ML-DSA-87", ML_DSA_87)):
        t = time.perf_counter()
        pk, sk = alg.keygen()
        kg = (time.perf_counter() - t) * 1000
        sig = alg.sign(sk, MSG)
        assert alg.verify(pk, MSG, sig)
        rows.append({"family": "ML-DSA (FIPS 204)", "scheme": name, "implementation": info["ml_dsa"],
                     "public_key_bytes": len(pk), "signature_bytes": len(sig), "signatures_per_key": None,
                     "stateful": False, "keygen_ms": round(kg, 1), "sign_ms": round(med(lambda: alg.sign(sk, MSG), 5), 2),
                     "verify_ms": round(med(lambda: alg.verify(pk, MSG, sig), 5), 3),
                     "verify_ms_contract_code": None, "verify_hash_calls_max": None,
                     "cnsa2_recommended": name == "ML-DSA-87"})


SLH_SETS = ("SLH-DSA-SHA2-128s", "SLH-DSA-SHA2-128f", "SLH-DSA-SHA2-192s")


def slh_vectors(info):
    """Validate slh-dsa against ACVP sigVer for SLH_SETS; returns {set: (passed, total)}."""
    import slhdsa
    src = "/tmp/qdv/ext/acvp/gen-val/json-files/SLH-DSA-sigVer-FIPS205/internalProjection.json"
    sub_path = os.path.join(DATA, "vectors", "acvp", "slh-dsa-sigver-subset.json")
    if os.path.exists(src):
        full = json.load(open(src))
        groups = [g for g in full["testGroups"] if g["parameterSet"] in SLH_SETS
                  and g.get("signatureInterface") == "external" and g.get("preHash") == "pure"]
        json.dump({"upstream": "usnistgov/ACVP-Server gen-val/json-files/SLH-DSA-sigVer-FIPS205/internalProjection.json",
                   "upstream_sha256": hashlib.sha256(open(src, "rb").read()).hexdigest(),
                   "filter": "parameterSet in " + ", ".join(SLH_SETS) + "; external interface; pure",
                   "testGroups": groups}, open(sub_path, "w"))
    sub = json.load(open(sub_path))
    out = {}
    for g in sub["testGroups"]:
        par = getattr(slhdsa, g["parameterSet"].replace("SLH-DSA-", "").lower().replace("-", "_"))
        for t in g["tests"]:
            pk = slhdsa.PublicKey.from_digest(bytes.fromhex(t["pk"]), par)
            ok = pk.verify_pure(bytes.fromhex(t["message"]), bytes.fromhex(t["signature"]),
                                bytes.fromhex(t.get("context", "")))
            p, n = out.get(g["parameterSet"], (0, 0))
            out[g["parameterSet"]] = (p + (ok == t["testPassed"]), n + 1)
    return out


def bench_slh(rows, info):
    try:
        import slhdsa
    except ImportError:
        info["slh_dsa"] = "slh-dsa not installed; skipped"
        return
    info["slh_dsa"] = "slh-dsa " + md.version("slh-dsa")
    info["slh_dsa_acvp_sigver"] = {k: list(v) for k, v in slh_vectors(info).items()}
    for name in SLH_SETS:
        par = getattr(slhdsa, name.replace("SLH-DSA-", "").lower().replace("-", "_"))
        t = time.perf_counter()
        kp = slhdsa.KeyPair.gen(par)
        kg = (time.perf_counter() - t) * 1000
        sig = kp.sign_pure(MSG)
        assert kp.verify_pure(MSG, sig)
        reps = 1 if name.endswith("s") else 3
        rows.append({"family": "SLH-DSA (FIPS 205)", "scheme": name, "implementation": info["slh_dsa"],
                     "public_key_bytes": len(kp.pub.digest()), "signature_bytes": len(sig),
                     "signatures_per_key": None, "stateful": False, "keygen_ms": round(kg, 1),
                     "sign_ms": round(med(lambda: kp.sign_pure(MSG), reps), 1),
                     "verify_ms": round(med(lambda: kp.verify_pure(MSG, sig), 5), 3),
                     "verify_ms_contract_code": None, "verify_hash_calls_max": None, "cnsa2_recommended": False})


def bench_ecdsa(rows, info):
    from eth_keys import keys as ek
    info["ecdsa"] = "eth_keys " + md.version("eth-keys") + ", backend " + type(ek.PrivateKey(b"\x01" * 32).backend).__name__
    sk = ek.PrivateKey(hashlib.sha256(b"bench").digest())
    h = hashlib.sha3_256(MSG).digest()
    sig = sk.sign_msg_hash(h)
    rows.append({"family": "ECDSA (today)", "scheme": "secp256k1 recoverable", "implementation": info["ecdsa"],
                 "public_key_bytes": 64, "signature_bytes": len(sig.to_bytes()), "signatures_per_key": None,
                 "stateful": False, "keygen_ms": None, "sign_ms": round(med(lambda: sk.sign_msg_hash(h), 20), 3),
                 "verify_ms": round(med(lambda: sig.recover_public_key_from_msg_hash(h), 20), 3),
                 "verify_ms_contract_code": None, "verify_hash_calls_max": None, "cnsa2_recommended": False})


def main():
    rows, info = [], {"python": sys.version.split()[0], "machine": platform.machine(),
                      "message_bytes": len(MSG), "date": time.strftime("%Y-%m-%d", time.gmtime())}
    bench_lms(rows)
    bench_ecdsa(rows, info)
    bench_mldsa(rows, info)
    bench_slh(rows, info)
    json.dump({"info": info, "rows": rows}, open(os.path.join(DATA, "bench.json"), "w"), indent=1)
    with open(os.path.join(DATA, "bench.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(f"{r['scheme']:<45} pk {r['public_key_bytes']:>5} sig {r['signature_bytes']:>6} "
              f"sign {r['sign_ms']} ms verify {r['verify_ms']} ms")
    print(json.dumps(info, indent=1))


if __name__ == "__main__":
    main()
