"""One command: python3 reproduce.py
Recomputes every number from data/inputs and data/sources, runs the independent recompute,
the tests and the leak scan, then rewrites MANIFEST.json. No network."""
import subprocess
import sys
import os

HERE = os.path.dirname(os.path.abspath(__file__))
steps = [
    [sys.executable, "-I", "scripts/budget.py"],
    [sys.executable, "-I", "scripts/recompute.py"],
    [sys.executable, "-m", "pytest", "-q", "tests"],
    [sys.executable, "-I", "scripts/leak_scan.py"],
    [sys.executable, "-I", "scripts/manifest.py"],
]
for s in steps:
    print("$", " ".join(s[1:]))
    r = subprocess.run(s, cwd=HERE)
    if r.returncode:
        sys.exit(r.returncode)
print("reproduce: all steps passed")
