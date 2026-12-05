#!/usr/bin/env python3
"""Writes MANIFEST.sha256 (sha256sum format) for every file in this folder except itself."""
import hashlib, os
HERE = os.path.dirname(os.path.abspath(__file__))
rows = []
for root, dirs, files in os.walk(HERE):
    dirs[:] = sorted(d for d in dirs if d not in ("__pycache__",))
    for f in sorted(files):
        p = os.path.join(root, f)
        rel = os.path.relpath(p, HERE)
        if rel == "MANIFEST.sha256":
            continue
        rows.append(f"{hashlib.sha256(open(p, 'rb').read()).hexdigest()}  {rel}")
open(os.path.join(HERE, "MANIFEST.sha256"), "w").write("\n".join(sorted(rows, key=lambda r: r[66:])) + "\n")
print(len(rows), "files")
