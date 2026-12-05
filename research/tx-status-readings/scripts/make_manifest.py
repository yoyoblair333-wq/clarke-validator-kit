"""Write MANIFEST.sha256 (sha256 of every file in this folder except the manifest itself). Standard library only."""
import hashlib
import os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
rows = []
for root, dirs, files in os.walk(HERE):
    dirs[:] = sorted(d for d in dirs if d not in ("__pycache__", "_pins", "node_modules"))
    for f in sorted(files):
        p = os.path.relpath(os.path.join(root, f), HERE)
        if p == "MANIFEST.sha256" or f.endswith(".pyc"):
            continue
        rows.append(f"{hashlib.sha256(open(os.path.join(root, f), 'rb').read()).hexdigest()}  {p}")
with open(os.path.join(HERE, "MANIFEST.sha256"), "w") as fh:
    fh.write("\n".join(sorted(rows, key=lambda r: r.split("  ", 1)[1])) + "\n")
print(len(rows), "files")
