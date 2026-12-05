#!/usr/bin/env python3
"""One command: rebuild and check everything offline (no transaction is sent unless --live).

    python reproduce.py            # prereg hash, raw-record hashes, lint, analysis, verify, leak scan, README, MANIFEST, tests
    python reproduce.py --live     # first resume the studionet run (resumable; cap 40 tx) and collect receipts

Exit code 0 only if every step passes.
"""
import hashlib
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
LIVE_PY = os.environ.get("LIVE_PY", "/tmp/glv/bin/python")


def sha(p):
    return hashlib.sha256(open(os.path.join(HERE, p), "rb").read()).hexdigest()


def step(name, cmd, out=None):
    print(f"== {name}", flush=True)
    if out:
        with open(os.path.join(HERE, out), "w") as f:
            r = subprocess.run(cmd, cwd=HERE, stdout=f, stderr=subprocess.STDOUT)
        print(open(os.path.join(HERE, out)).read().strip())
    else:
        r = subprocess.run(cmd, cwd=HERE)
    if r.returncode:
        sys.exit(f"step failed: {name}")


def main():
    sys.path.insert(0, HERE)
    from tokamp import lineage
    print("== pre-registration hash")
    if sha("data/prereg.json") != lineage.PREREG_SHA256:
        sys.exit("data/prereg.json does not match the registered hash")
    print("   ok", lineage.PREREG_SHA256)
    if "--live" in sys.argv:
        step("studionet run (resumable)", [LIVE_PY, "-m", "tokamp.live", "send"])
        step("collect receipts", [LIVE_PY, "-m", "tokamp.live", "collect", "--wait"])
    elif os.path.exists(os.path.join(HERE, "MANIFEST.json")):
        print("== raw records unchanged since the manifest")
        man = {f["path"]: f["sha256"] for f in json.load(open(os.path.join(HERE, "MANIFEST.json")))["files"]}
        for p in ("data/raw_transactions.jsonl.gz", "data/runs.jsonl", "data/token_counts.json", "data/prices.json"):
            if man.get(p) != sha(p):
                sys.exit(f"{p} differs from MANIFEST.json")
        print("   ok")
    step("genvm-lint", ["genvm-lint", "check", "contracts/tok_amp.py"], out="data/genvm_lint.txt")
    step("analysis", [PY, "-m", "tokamp.analyze"])
    step("independent verification", [PY, "verify.py"])
    step("leak scan", [PY, "-m", "tokamp.lineage", "leaks"])
    step("README", [PY, "-m", "tokamp.report"])
    step("tests", [PY, "-m", "pytest"])
    step("MANIFEST", [PY, "-m", "tokamp.lineage", "manifest"])
    step("README matches data", [PY, "-m", "tokamp.report", "--check"])
    print("reproduce: all steps passed")


if __name__ == "__main__":
    main()
