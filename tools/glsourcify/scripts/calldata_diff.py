"""S4: decode 5,000 random values encoded by genlayer-py 0.19.2 with glsourcify's standard-library decoder.

Needs genlayer-py 0.19.2 installed (only for the encoder): venv/bin/python -I scripts/calldata_diff.py [--out data/calldata_diff.json]
"""
import json
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from glsourcify import calldata  # noqa: E402

import importlib.metadata  # noqa: E402
from genlayer_py.abi import calldata as glcd  # noqa: E402
from genlayer_py.types import CalldataAddress  # noqa: E402

ALPHA = "abcXYZ019 _-éß中а\U0001f600\n\t\"\\"


def gen(rnd, depth):
    k = rnd.randrange(9 if depth < 4 else 7)
    if k == 0:
        return None, None
    if k == 1:
        b = rnd.random() < 0.5
        return b, b
    if k == 2:
        n = rnd.choice([0, 1, -1, 127, 128, -128, -129, 2 ** 64, -(2 ** 64)]) if rnd.random() < 0.3 else rnd.randint(-2 ** 300, 2 ** 300)
        return n, n
    if k == 3:
        s = "".join(rnd.choice(ALPHA) for _ in range(rnd.randrange(40)))
        return s, s
    if k == 4:
        b = bytes(rnd.randrange(256) for _ in range(rnd.randrange(70)))
        return b, {"$bytes": b.hex()}
    if k == 5:
        a = bytes(rnd.randrange(256) for _ in range(20))
        return CalldataAddress(a), {"$address": "0x" + a.hex()}
    if k == 6:
        s = "".join(rnd.choice(ALPHA) for _ in range(rnd.randrange(6)))
        return s, s
    if k == 7:
        xs = [gen(rnd, depth + 1) for _ in range(rnd.randrange(6))]
        return [x for x, _ in xs], [y for _, y in xs]
    d, e = {}, {}
    for _ in range(rnd.randrange(6)):
        key = "".join(rnd.choice(ALPHA) for _ in range(rnd.randrange(1, 8)))
        x, y = gen(rnd, depth + 1)
        d[key], e[key] = x, y
    return d, e


def main():
    rnd = random.Random(20261205)
    ok = 0
    fails = []
    for i in range(5000):
        v, expect = gen(rnd, 0)
        enc = glcd.encode(v)
        try:
            got = calldata.decode(enc)
            good = calldata.canonical_json(got) == calldata.canonical_json(expect)
        except Exception as e:
            good, got = False, repr(e)
        ok += good
        if not good and len(fails) < 10:
            fails.append({"i": i, "hex": enc.hex()[:200], "got": str(got)[:200]})
    # truncation and trailing-byte controls must raise
    neg = 0
    for bad in [b"\x0c", b"\x0e\x04args", b"\x18" + b"\x00" * 19, b"\x00\x00", b"\x80"]:
        try:
            calldata.decode(bad)
        except calldata.CalldataError:
            neg += 1
    res = {"genlayer_py": importlib.metadata.version("genlayer-py"), "values": 5000, "round_trip_equal": ok, "failures": fails,
           "malformed_rejected": neg, "malformed_total": 5}
    print(f"S4 calldata: {ok} / 5000 round-trip equal (genlayer-py {res['genlayer_py']}); malformed rejected {neg} / 5")
    if "--out" in sys.argv:
        with open(os.path.join(ROOT, sys.argv[sys.argv.index("--out") + 1]), "w") as f:
            json.dump(res, f, indent=1)
            f.write("\n")


if __name__ == "__main__":
    main()
