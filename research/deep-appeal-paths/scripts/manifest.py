#!/usr/bin/env python3
"""Write MANIFEST.sha256: sha256 of every file in this folder except the manifest itself."""
import glob
import hashlib
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
lines = []
for p in sorted(glob.glob(os.path.join(ROOT, "**", "*"), recursive=True)):
    rel = os.path.relpath(p, ROOT)
    if os.path.isdir(p) or "__pycache__" in rel or rel.endswith(".pyc") or rel == "MANIFEST.sha256" or rel.startswith("sim" + os.sep):
        continue
    lines.append(f"{hashlib.sha256(open(p, 'rb').read()).hexdigest()}  {rel}")
open(os.path.join(ROOT, "MANIFEST.sha256"), "w").write("\n".join(lines) + "\n")
print(len(lines), "files")
