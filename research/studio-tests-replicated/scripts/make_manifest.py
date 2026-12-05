"""Write MANIFEST.sha256 (sha256 of every file in this folder except the manifest itself, sorted)."""
import hashlib
import os

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
rows = []
for d, ds, fs in os.walk(root):
    ds[:] = [x for x in ds if x != "__pycache__"]
    for f in fs:
        rel = os.path.relpath(os.path.join(d, f), root)
        if rel != "MANIFEST.sha256":
            rows.append(f"{hashlib.sha256(open(os.path.join(d, f), 'rb').read()).hexdigest()}  {rel}")
open(os.path.join(root, "MANIFEST.sha256"), "w").write("\n".join(sorted(rows, key=lambda r: r[66:])) + "\n")
print(len(rows), "files")
