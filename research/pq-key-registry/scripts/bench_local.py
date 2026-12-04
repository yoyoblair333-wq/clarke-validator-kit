"""Local CPython timing of the contract's pure-Python verifiers (reference only; GenVM runs them as WebAssembly).

    python3 scripts/bench_local.py   ->  data/bench_local.json
"""
import json
import os
import platform
import statistics
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import pqreg  # noqa: E402
from pqreg import keys, secp  # noqa: E402

MASTER = b"\x55" * 32  # TEST-ONLY fixed master; nothing secret


def bench(fn, n=15):
    ts = []
    for _ in range(n):
        t = time.perf_counter()
        assert fn()
        ts.append((time.perf_counter() - t) * 1000)
    return round(statistics.median(ts), 2)


def main():
    out = {"python": platform.python_version(), "machine": platform.machine(), "median_ms": {}}
    with tempfile.TemporaryDirectory() as d:
        for label, scheme, lt in (("LMS-M32-H10-W4", "LMS-SHA256", (6, 3)), ("LMS-M24-H10-W4", "LMS-SHA256", (11, 7)),
                                  ("ML-DSA-44", "ML-DSA-44", None), ("SLH-DSA-SHA2-128s", "SLH-DSA-SHA2-128s", None)):
            k = keys.demo_pq_key(MASTER, "bench", scheme, lms_types=lt or (6, 3), state_dir=d)
            msg = b"x" * 200
            _, sig = k.sign(msg)
            out["median_ms"][label] = bench(lambda: pqreg.pq_verify(k.scheme, k.pk, msg, sig))
    from eth_account import Account
    from eth_account.messages import encode_defunct
    priv = keys.derive_secp(MASTER, "bench")
    dg = os.urandom(32)
    sig = bytes(Account.sign_message(encode_defunct(primitive=dg), private_key=priv).signature)
    out["median_ms"]["secp256k1-ecrecover+keccak"] = bench(lambda: secp.ecrecover_address(secp.eth_personal_digest(dg), sig))
    json.dump(out, open(os.path.join(ROOT, "data", "bench_local.json"), "w"), indent=1, sort_keys=True)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
