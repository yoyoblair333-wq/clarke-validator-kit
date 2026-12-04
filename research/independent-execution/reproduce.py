"""One command: regenerate every number in README.md from the raw data, offline.

    python reproduce.py

1. checks data/live/SHA256SUMS (the raw studionet records and the live run log)
2. iex.analyze  -> data/seats.csv, tables, data/lazy_sim.json, data/summary.json   (producer)
3. verify.py --write -> data/crosscheck.json                                       (independent re-derivation)
4. iex.manifest -> MANIFEST.json
5. pytest (offline)
Never sends a transaction. Exit code 0 only if every step passes.
"""
import hashlib
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def check_raw():
    path = os.path.join(HERE, "data", "live", "SHA256SUMS")
    for line in open(path, encoding="utf-8"):
        want, name = line.split()
        got = hashlib.sha256(open(os.path.join(HERE, "data", "live", name), "rb").read()).hexdigest()
        if got != want:
            sys.exit("raw file changed: " + name)
    print("raw data: SHA-256 OK")


def step(*cmd):
    print("$", " ".join(cmd), flush=True)
    r = subprocess.run([sys.executable, *cmd], cwd=HERE)
    if r.returncode:
        sys.exit(r.returncode)


if __name__ == "__main__":
    check_raw()
    step("-m", "iex.analyze")
    step("verify.py", "--write")
    step("-m", "iex.manifest")
    step("-m", "pytest")
    print("reproduce: all steps passed")
