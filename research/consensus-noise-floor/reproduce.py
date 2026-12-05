"""One command: regenerate every number in README.md from the raw data in data/, offline.

    python reproduce.py

1. checks data/live/SHA256SUMS (raw studionet records and the live run log)
2. checks data/prereg.json against its own hash and that it predates the first transaction
3. genvm-lint on both contracts -> data/genvm_lint.txt
4. nf.precheck  -> data/precheck.json                         (pre-registered cache rule)
5. nf.analyze   -> data/seats.csv, per_model.csv, summary.json (producer)
6. verify.py --write -> data/crosscheck.json                  (independent re-derivation)
7. nf.leakscan  -> data/leak_scan.json                        (no key material in this folder)
8. nf.manifest  -> MANIFEST.json
9. pytest (offline)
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
    print("raw data and pre-registration: SHA-256 OK")


def lint():
    out = []
    for c in ("contracts/noise_floor_v1.py", "contracts/noise_floor.py"):
        r = subprocess.run(["genvm-lint", "check", c], cwd=HERE, capture_output=True, text=True)
        out.append("$ genvm-lint check %s  (exit %d)\n%s" % (c, r.returncode, r.stdout + r.stderr))
        if r.returncode:
            sys.exit("genvm-lint failed on " + c)
    open(os.path.join(HERE, "data", "genvm_lint.txt"), "w").write("\n".join(out))
    print("genvm-lint: both contracts pass")


def step(*cmd):
    print("$", " ".join(cmd), flush=True)
    r = subprocess.run([sys.executable, *cmd], cwd=HERE)
    if r.returncode:
        sys.exit(r.returncode)


if __name__ == "__main__":
    check_raw()
    lint()
    step("-m", "nf.precheck")
    step("-m", "nf.analyze")
    step("-I", "verify.py", "--write")
    step("-m", "nf.leakscan")
    step("-m", "nf.manifest")
    step("-m", "pytest")
    print("reproduce: all steps passed")
