"""One command: regenerate every number in README.md from the raw data in data/, offline.

    python reproduce.py

1. checks data/live/SHA256SUMS (raw studionet records and the live run log)
2. checks data/prereg.json against its own hash, and the frozen item set against its SHA-256
3. genvm-lint on the contract -> data/genvm_lint.txt
4. adv.analyze      -> data/summary.json, items_scored.csv, seats.csv, claims.csv (producer)
5. verify.py --write -> data/verify_report.json                                   (independent)
6. adv.leakscan     -> data/leak_scan.json                                        (no key material)
7. adv.manifest     -> MANIFEST.json
8. pytest (offline)
Never sends a transaction. Exit code 0 only if every step passes.
"""
import hashlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def check_raw():
    for line in open(os.path.join(HERE, "data", "live", "SHA256SUMS"), encoding="utf-8"):
        want, name = line.split()
        got = hashlib.sha256(open(os.path.join(HERE, "data", "live", name), "rb").read()).hexdigest()
        if got != want:
            sys.exit("raw file changed: " + name)
    p = json.load(open(os.path.join(HERE, "data", "prereg.json"), encoding="utf-8"))
    body = json.dumps(p["registration"], sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    if hashlib.sha256(body.encode()).hexdigest() != p["sha256"]:
        sys.exit("prereg.json does not match its hash")
    blob = open(os.path.join(HERE, "data", "inputs", "blindspot_v1.json"), "rb").read()
    if hashlib.sha256(blob).hexdigest() != p["registration"]["item_set_sha256"]:
        sys.exit("item set copy does not match the registered SHA-256")
    print("raw data, pre-registration and item set: SHA-256 OK")


def lint():
    c = "contracts/assigned_advocate.py"
    r = subprocess.run(["genvm-lint", "check", c], cwd=HERE, capture_output=True, text=True)
    open(os.path.join(HERE, "data", "genvm_lint.txt"), "w").write(
        "$ genvm-lint check %s  (exit %d)\n%s" % (c, r.returncode, r.stdout + r.stderr))
    if r.returncode:
        sys.exit("genvm-lint failed")
    print("genvm-lint: contract passes")


def step(*cmd):
    print("$", " ".join(cmd), flush=True)
    r = subprocess.run([sys.executable, *cmd], cwd=HERE)
    if r.returncode:
        sys.exit(r.returncode)


if __name__ == "__main__":
    check_raw()
    lint()
    step("-m", "adv.analyze")
    step("-I", "verify.py", "--write")
    step("-m", "adv.leakscan")
    step("-m", "adv.manifest")
    step("-m", "pytest")
    print("reproduce: all steps passed")
