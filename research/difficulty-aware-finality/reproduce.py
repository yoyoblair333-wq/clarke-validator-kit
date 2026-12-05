"""One command: rebuild everything from data/inputs/ and the saved studionet receipts, then test and verify.

    python3 reproduce.py              # offline, under a minute
    python3 reproduce.py --snapshot   # first re-copy inputs from the sibling kit studies
    python3 reproduce.py --live       # also re-run the studionet transactions (needs /tmp/glv/bin/python, <= 30 tx)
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
    run(py, "-c", "from dfin import data; data.build()")
    run(py, "-c", "from dfin import evaluate; evaluate.run()")
    run(py, "scripts/make_contract.py")
    run(py, "-m", "dfin.live", "plan")
    if "--live" in sys.argv:
        run("/tmp/glv/bin/python", "-m", "dfin.live", "submit")
    if os.path.exists(os.path.join(ROOT, "data", "live_run.json")):
        run(py, "-m", "dfin.live", "compare")
    run(py, "scripts/build_summary.py")
    with open(os.path.join(ROOT, "data", "genvm_lint.txt"), "w") as f:
        subprocess.run(["genvm-lint", "check", "contracts/difficulty_finality.py"], cwd=ROOT, stdout=f, stderr=subprocess.STDOUT)
    run(py, "-m", "pytest")
    art = os.path.join(ROOT, "artifacts")          # empty folder the contract-test plugin creates
    if os.path.isdir(art) and not os.listdir(art):
        os.rmdir(art)
    run(py, "verify.py")
    run(py, "scripts/leak_scan.py")
    run(py, "scripts/manifest.py")


if __name__ == "__main__":
    main()
