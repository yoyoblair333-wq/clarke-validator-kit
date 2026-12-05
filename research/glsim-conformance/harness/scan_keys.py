"""Pre-commit check: no private key from the local test-key file appears in this folder. Prints counts only.

python3 -I harness/scan_keys.py [FOLDER]
"""
import json
import os
import sys

folder = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
path = os.environ.get("GLKIT_KEYS") or os.path.expanduser("~/.config/glkit/keys.json")
vals = [v.lower().removeprefix("0x") for v in json.load(open(path)).values() if isinstance(v, str) and len(v) >= 64]
hits, files = 0, 0
for d, _, fs in os.walk(folder):
    for f in fs:
        files += 1
        t = open(os.path.join(d, f), "rb").read().decode("utf-8", "replace").lower()
        hits += sum(1 for v in vals if v in t)
print(f"scanned {files} files against {len(vals)} keys: {hits} hits")
sys.exit(1 if hits else 0)
