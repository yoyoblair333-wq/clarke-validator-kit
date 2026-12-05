"""Write MANIFEST.sha256 for every file in this folder except the manifest itself."""
import hashlib
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
lines = []
for dp, dn, fn in os.walk(ROOT):
    dn[:] = sorted(d for d in dn if d != "__pycache__")
    for f in sorted(fn):
        p = os.path.join(dp, f)
        r = os.path.relpath(p, ROOT)
        if r == "MANIFEST.sha256":
            continue
        lines.append(f"{hashlib.sha256(open(p, 'rb').read()).hexdigest()}  {r}")
open(os.path.join(ROOT, "MANIFEST.sha256"), "w").write("\n".join(sorted(lines, key=lambda l: l.split('  ', 1)[1])) + "\n")
print(len(lines), "files")
