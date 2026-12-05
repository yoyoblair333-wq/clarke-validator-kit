#!/usr/bin/env python3
"""Write MANIFEST.sha256 for this folder: python3 -I scripts/make_manifest.py ."""
import hashlib, os, sys
root = sys.argv[1]
rows = []
for dp, dn, fn in os.walk(root):
    dn[:] = sorted(x for x in dn if x != "__pycache__")
    for f in sorted(fn):
        rel = os.path.relpath(os.path.join(dp, f), root)
        if rel == "MANIFEST.sha256" or rel.endswith(".pyc"):
            continue
        rows.append((rel, hashlib.sha256(open(os.path.join(dp, f), "rb").read()).hexdigest()))
open(os.path.join(root, "MANIFEST.sha256"), "w").write("".join("%s  %s\n" % (h, r) for r, h in sorted(rows)))
print(len(rows))
