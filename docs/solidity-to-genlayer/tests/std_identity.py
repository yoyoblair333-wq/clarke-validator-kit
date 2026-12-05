#!/usr/bin/env python3
"""Compare the std files Direct Mode loaded with genvm's source tree at the pinned tag.

    python3 tests/std_identity.py /path/to/genvm      # a checkout of tag v0.2.16 (387e1a66)

Writes data/std_identity.json. The same runner hash is what studionet accepts, so a full
match means Direct Mode, studionet and the cited genvm lines are the same std code.
"""
import hashlib
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    genvm = sys.argv[1]
    head = subprocess.run(["git", "-C", genvm, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    src = os.path.join(genvm, "runners", "genlayer-py-std", "src")
    loaded = json.load(open(os.path.join(ROOT, "data", "direct_results.json")))["tests"][
        "test_sdk_files_are_the_pinned_std"]["observed"]["files"]["$dict"]
    rows = {}
    for rel, h in sorted(loaded.items()):
        p = os.path.join(src, rel)
        g = hashlib.sha256(open(p, "rb").read()).hexdigest() if os.path.exists(p) else None
        rows[rel] = {"loaded": h, "genvm": g, "match": g == h}
    out = {"genvm_commit": head, "genvm_path": "runners/genlayer-py-std/src", "files": rows,
           "matched": sum(r["match"] for r in rows.values()), "total": len(rows)}
    with open(os.path.join(ROOT, "data", "std_identity.json"), "w") as f:
        json.dump(out, f, indent=1, sort_keys=True)
        f.write("\n")
    print(out["matched"], "/", out["total"], "std files identical at", head)


if __name__ == "__main__":
    main()
