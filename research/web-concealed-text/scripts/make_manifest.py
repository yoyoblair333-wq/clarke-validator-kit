#!/usr/bin/env python3
"""Write MANIFEST.sha256: the SHA-256 of every file in this folder except the manifest itself."""
import hashlib
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
lines = []
for dp, dn, fn in os.walk(ROOT):
    dn[:] = sorted(d for d in dn if d != "__pycache__")
    for f in sorted(fn):
        rel = os.path.relpath(os.path.join(dp, f), ROOT)
        if rel == "MANIFEST.sha256":
            continue
        lines.append("%s  %s" % (hashlib.sha256(open(os.path.join(dp, f), "rb").read()).hexdigest(), rel))
open(os.path.join(ROOT, "MANIFEST.sha256"), "w").write("\n".join(sorted(lines, key=lambda l: l[66:])) + "\n")
print(len(lines), "files")
