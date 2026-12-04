"""One command: regenerate every number in README.md from data/, offline. Never sends a transaction.

    python reproduce.py

1. checks data/inputs/SHA256SUMS (every input receipt and label file) and data/live/SHA256SUMS (the raw
   studionet receipts of this study's own 4 transactions)
2. genvm-lint on the contract                         -> data/genvm_lint.txt
3. pps.build    -> data/items.csv, reports.csv, validators.csv, precheck.json        (producer)
4. pps.analyze  -> data/matrix.csv, scores.csv, summary.json, bootstrap.json          (producer, ~30 s)
5. verify.py    -> data/verify_report.json  (independent rebuild from raw receipts, own code)
6. pps.lineage leaks (data/leak_scan.json) and manifest (MANIFEST.json)
7. pytest (offline; contract tests run the real GenVM Python SDK in direct mode)
Exit code 0 only if every step passes. The only network step (pps.live submit) is not part of this.
"""
import hashlib
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def check_sums(folder):
    path = os.path.join(HERE, "data", folder, "SHA256SUMS")
    n = 0
    for line in open(path, encoding="utf-8"):
        if not line.strip() or line.startswith("#"):
            continue
        want, name = line.rstrip("\n").split("  ", 1)
        got = hashlib.sha256(open(os.path.join(HERE, "data", folder, name), "rb").read()).hexdigest()
        if got != want:
            sys.exit(f"input changed: data/{folder}/{name}")
        n += 1
    print(f"data/{folder}: {n} files, SHA-256 OK")


def step(*cmd, py=True, out=None):
    full = [sys.executable, *cmd] if py else list(cmd)
    print("$", " ".join(full[1:] if py else full), flush=True)
    if out:
        r = subprocess.run(full, cwd=HERE, capture_output=True, text=True)
        open(os.path.join(HERE, out), "w").write(r.stdout + r.stderr)
    else:
        r = subprocess.run(full, cwd=HERE)
    if r.returncode:
        sys.exit(r.returncode)


if __name__ == "__main__":
    check_sums("inputs")
    check_sums("live")
    step("genvm-lint", "check", "contracts/peer_scores.py", py=False, out="data/genvm_lint.txt")
    step("-m", "pps.build")
    step("-m", "pps.analyze", out="/dev/null")
    step("verify.py")
    step("-m", "pps.lineage", "leaks")
    step("-m", "pps.lineage", "manifest")
    step("-m", "pytest")
    art = os.path.join(HERE, "artifacts")            # genlayer-test creates an empty folder; leave none behind
    if os.path.isdir(art) and not os.listdir(art):
        os.rmdir(art)
    print("reproduce: all steps passed")
