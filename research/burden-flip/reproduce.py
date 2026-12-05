"""One command: rebuild every number from data/inputs/ and the saved studionet receipts, then lint, test and verify.

    python3 reproduce.py              # offline, under a minute
    python3 reproduce.py --snapshot   # first re-copy inputs from the sibling kit studies (read-only for them)
    python3 reproduce.py --live       # also (re)send the studionet transactions; resumable, never re-sends a
                                      # decided step (needs /tmp/glv/bin/python with genlayer-py; <= 98 tx)

data/blindspot_v1.json and data/prereg.json are write-once: this script only checks them, never rewrites them.
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))


def run(*cmd):
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=ROOT, check=True)


def main():
    py = sys.executable
    if "--snapshot" in sys.argv:
        run(py, "scripts/snapshot.py")
    run(py, "scripts/freeze_blindspot.py", "--check")
    if "--live" in sys.argv:
        run("/tmp/glv/bin/python", "-m", "bflip.live", "submit")
    run(py, "-m", "bflip.analyze")
    if "--live" in sys.argv:
        run("/tmp/glv/bin/python", "-m", "bflip.live", "gate")
        run(py, "-m", "bflip.analyze")
    run(py, "scripts/build_summary.py")
    with open(os.path.join(ROOT, "data", "genvm_lint.txt"), "w") as f:
        subprocess.run(["genvm-lint", "check", "contracts/burden_flip.py"], cwd=ROOT, stdout=f, stderr=subprocess.STDOUT)
    run(py, "-m", "pytest")
    art = os.path.join(ROOT, "artifacts")          # empty folder the contract-test plugin creates
    if os.path.isdir(art) and not os.listdir(art):
        os.rmdir(art)
    run(py, "verify.py")
    run(py, "scripts/leak_scan.py")
    run(py, "scripts/manifest.py")


if __name__ == "__main__":
    main()
