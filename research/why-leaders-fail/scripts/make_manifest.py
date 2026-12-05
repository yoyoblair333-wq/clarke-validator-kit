"""Write MANIFEST.sha256: SHA-256 of every file in this folder except the manifest itself."""
import hashlib
import os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
lines = []
for dp, dn, fn in os.walk(HERE):
    dn[:] = sorted(d for d in dn if d != "__pycache__")
    for f in sorted(fn):
        p = os.path.relpath(os.path.join(dp, f), HERE)
        if p == "MANIFEST.sha256":
            continue
        lines.append(f"{hashlib.sha256(open(os.path.join(HERE, p), 'rb').read()).hexdigest()}  {p}")
open(os.path.join(HERE, "MANIFEST.sha256"), "w").write("\n".join(lines) + "\n")
print(len(lines), "files")
