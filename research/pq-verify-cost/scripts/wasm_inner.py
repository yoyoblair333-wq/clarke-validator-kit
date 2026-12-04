"""Runs INSIDE GenVM's own CPython WebAssembly build (see wasm_bench.py). Times every live
payload's verification with time.perf_counter (a real clock here: plain WASI, not GenVM's
frozen deterministic clock) and prints one JSON object."""
import base64
import json
import time

import pqv

D = base64.b64decode
REPS = 15


def med(xs):
    xs = sorted(xs)
    return xs[len(xs) // 2]


def timeit(fn, reps):
    ts = []
    for _ in range(reps):
        t = time.perf_counter()
        fn()
        ts.append(time.perf_counter() - t)
    return ts


def main():
    out = {"shake": pqv.shake_backend(), "payloads": {}, "hash": {}}
    pay = json.load(open("/work/data/payloads.json"))["cases"]
    for p in pay:
        a = [D(p[k]) for k in ("pk", "msg", "sig", "ctx")]
        bad = D(p["sig_tampered"])
        ok = pqv.verify(p["scheme"], p["param"], *a)
        nok = pqv.verify(p["scheme"], p["param"], a[0], a[1], bad, a[3])
        ts = timeit(lambda: pqv.verify(p["scheme"], p["param"], *a), REPS)
        tb = timeit(lambda: pqv.verify(p["scheme"], p["param"], a[0], a[1], bad, a[3]), 5)
        out["payloads"][p["id"]] = {"valid": ok, "tampered": nok, "ms_median": med(ts) * 1000,
                                    "ms_min": min(ts) * 1000, "ms_max": max(ts) * 1000, "n": REPS,
                                    "tampered_ms_median": med(tb) * 1000}
    for kind in ("sha256", "shake256"):
        def loop(kind=kind):
            x = bytes(64)
            for _ in range(20000):
                x = pqv.sha256(x) + x[:32] if kind == "sha256" else pqv.shake256(x, 64)
        ts = timeit(loop, 5)
        out["hash"][kind] = {"us_per_call": med(ts) * 1e6 / 20000, "n": 5}
    def nothing():
        return None
    out["empty_call_us"] = med(timeit(nothing, 101)) * 1e6
    print("PQCOST-JSON " + json.dumps(out))


main()
