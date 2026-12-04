"""Write MANIFEST.json: SHA-256 of every file in this study except the manifest itself."""
import hashlib
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = {"__pycache__", ".pytest_cache", ".venv"}

files = {}
for root, dirs, fs in os.walk(ROOT):
    dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
    for fn in sorted(fs):
        rel = os.path.relpath(os.path.join(root, fn), ROOT)
        if rel in ("MANIFEST.json", "data/crosscheck_verify.json") or rel.endswith(".tmp"):
            continue
        files[rel] = hashlib.sha256(open(os.path.join(root, fn), "rb").read()).hexdigest()
json.dump({"schema": "manifest.v1", "algorithm": "sha256", "files": files}, open(os.path.join(ROOT, "MANIFEST.json"), "w"),
          indent=1, sort_keys=True)
print("MANIFEST.json:", len(files), "files")
