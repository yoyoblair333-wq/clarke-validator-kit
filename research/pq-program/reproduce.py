"""One command: python3 reproduce.py
Rebuilds data/claims_index.json from the sibling studies' data files, runs verify.py (every cited value re-read
and matched, every README number covered), the key-material leak scan, then rewrites and re-checks MANIFEST.json.
No network, no transactions."""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
steps = [
    [sys.executable, "scripts/build_index.py"],
    [sys.executable, "verify.py"],
    [sys.executable, "-I", "scripts/leak_scan.py"],
    [sys.executable, "-I", "scripts/manifest.py"],
    [sys.executable, "-I", "scripts/manifest.py", "--check"],
]
for s in steps:
    print("$", " ".join(s[1:]))
    r = subprocess.run(s, cwd=HERE, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    if r.returncode:
        sys.exit(r.returncode)
print("reproduce: all steps passed")
