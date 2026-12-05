#!/usr/bin/env python3
"""Remove `node_config` (each validator's model and provider settings) from the saved records.

    python3 tests/strip_node_config.py

No check uses these fields, and they describe the validators, not the contracts under test.
Applied to data/receipts/*.json and to the error objects in data/studionet.jsonl; the runner
also drops them when it saves new records.
"""
import glob
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def strip(o):
    if isinstance(o, dict):
        return {k: strip(v) for k, v in o.items() if k != "node_config"}
    if isinstance(o, list):
        return [strip(v) for v in o]
    return o


def main():
    n = 0
    for p in sorted(glob.glob(os.path.join(ROOT, "data", "receipts", "*.json"))):
        d = json.load(open(p))
        s = strip(d)
        if s != d:
            n += 1
            with open(p, "w") as f:
                json.dump(s, f, indent=1, sort_keys=True)
    p = os.path.join(ROOT, "data", "studionet.jsonl")
    lines = [json.loads(ln) for ln in open(p)]
    out = [strip(e) for e in lines]
    n += sum(1 for a, b in zip(lines, out) if a != b)
    with open(p, "w") as f:
        for e in out:
            f.write(json.dumps(e, sort_keys=True) + "\n")
    print(n, "records changed")


if __name__ == "__main__":
    main()
