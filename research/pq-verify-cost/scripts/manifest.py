#!/usr/bin/env python3
"""Write (or --check) MANIFEST.json: SHA-256 of every shipped file except MANIFEST.json itself."""
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = {"__pycache__", ".pytest_cache", "artifacts"}


def files():
    out = {}
    for d, ds, fs in os.walk(ROOT):
        ds[:] = sorted(x for x in ds if x not in SKIP_DIRS)
        for f in sorted(fs):
            rel = os.path.relpath(os.path.join(d, f), ROOT)
            if rel == "MANIFEST.json" or f.endswith(".pyc"):
                continue
            out[rel] = hashlib.sha256(open(os.path.join(d, f), "rb").read()).hexdigest()
    return out


if __name__ == "__main__":
    p = os.path.join(ROOT, "MANIFEST.json")
    if "--check" in sys.argv:
        old = json.load(open(p))["files"]
        new = files()
        bad = sorted(k for k in set(old) | set(new) if old.get(k) != new.get(k))
        print("MANIFEST:", "OK" if not bad else "differs: " + ", ".join(bad[:10]))
        sys.exit(1 if bad else 0)
    json.dump({"study": "research/pq-verify-cost", "algorithm": "sha256", "files": files()},
              open(p, "w"), indent=1, sort_keys=True)
    print(len(files()), "files")
