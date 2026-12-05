#!/usr/bin/env python3
"""Drop each validator's node_config (provider/model settings of the studionet validators) from the saved
receipts. No check uses it; every other receipt field is kept as returned.

    python3 scripts/redact_receipts.py data/arm_b/receipts
"""
import json
import os
import sys


def strip(x):
    if isinstance(x, dict):
        return {k: strip(v) for k, v in x.items() if k != "node_config"}
    if isinstance(x, list):
        return [strip(v) for v in x]
    return x


d = sys.argv[1]
for f in sorted(os.listdir(d)):
    p = os.path.join(d, f)
    r = json.load(open(p))
    json.dump(strip(r), open(p, "w"), indent=1, sort_keys=True)
print("done")
