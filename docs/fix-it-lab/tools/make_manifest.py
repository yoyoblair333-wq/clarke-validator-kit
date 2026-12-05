#!/usr/bin/env python3
"""Write MANIFEST.sha256: sha256 of every file in the lab except the manifest itself."""
import hashlib
import os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
rows = []
for root, dirs, files in os.walk(HERE):
    dirs[:] = sorted(d for d in dirs if d != "__pycache__" and not d.startswith("."))
    for f in sorted(files):
        p = os.path.relpath(os.path.join(root, f), HERE)
        if p == "MANIFEST.sha256" or f.startswith(".verify_") or f.endswith(".pyc"):
            continue
        rows.append((p, hashlib.sha256(open(os.path.join(HERE, p), "rb").read()).hexdigest()))
with open(os.path.join(HERE, "MANIFEST.sha256"), "w") as fh:
    for p, h in sorted(rows):
        fh.write(f"{h}  {p}\n")
print(len(rows), "files")
