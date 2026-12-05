"""Write MANIFEST.sha256: every file in this folder except the manifest itself, git-ignored probes and caches.

    python3 -I scripts/make_manifest.py
"""
import hashlib
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP = {"MANIFEST.sha256", "wasm/T.wasm", "wasm/V1.wasm", "wasm/V2.wasm"}
rows = []
for d, dirs, files in os.walk(ROOT):
    dirs[:] = sorted(x for x in dirs if x != "__pycache__")
    for f in sorted(files):
        rel = os.path.relpath(os.path.join(d, f), ROOT)
        if rel in SKIP:
            continue
        rows.append(f"{hashlib.sha256(open(os.path.join(d, f), 'rb').read()).hexdigest()}  {rel}")
open(os.path.join(ROOT, "MANIFEST.sha256"), "w").write("\n".join(sorted(rows, key=lambda r: r[66:])) + "\n")
print(len(rows), "files")
