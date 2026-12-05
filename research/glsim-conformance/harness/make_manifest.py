"""Write MANIFEST.sha256 for every file in this folder except the manifest itself.  python3 -I harness/make_manifest.py"""
import hashlib
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
lines = []
for d, ds, fs in os.walk(ROOT):
    ds[:] = sorted(x for x in ds if x != "__pycache__")
    for f in sorted(fs):
        rel = os.path.relpath(os.path.join(d, f), ROOT)
        if rel != "MANIFEST.sha256":
            lines.append(f"{hashlib.sha256(open(os.path.join(d, f), 'rb').read()).hexdigest()}  {rel}")
open(os.path.join(ROOT, "MANIFEST.sha256"), "w").write("\n".join(sorted(lines, key=lambda l: l.split('  ', 1)[1])) + "\n")
print(len(lines), "files")
