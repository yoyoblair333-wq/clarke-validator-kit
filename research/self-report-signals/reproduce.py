"""One command: rebuild everything from data/inputs/ and the saved studionet receipts, then test and verify.

    python3 reproduce.py              # offline, a few minutes
    python3 reproduce.py --snapshot   # first re-copy inputs from the sibling kit studies (hashes are re-checked)
    python3 reproduce.py --live       # also (re)run the studionet steps; resumable, finished steps are not re-sent
                                      # (needs /tmp/glv/bin/python with genlayer-py; cap 62 transactions)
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
        run(py, "-m", "srs.data", "snapshot")
    run(py, "-m", "srs.data", "build")
    run(py, "-c", "from srs import prereg; print('prereg ok', prereg.check())")
    if "--live" in sys.argv:
        live = "/tmp/glv/bin/python"
        run(live, "-m", "srs.live", "deploy")
        run(live, "-m", "srs.live", "answer")
    run(py, "-m", "srs.analyze")
    if "--live" in sys.argv:
        run("/tmp/glv/bin/python", "-m", "srs.live", "score")
    run(py, "-m", "srs.compare")
    run(py, "scripts/build_summary.py")
    with open(os.path.join(ROOT, "data", "genvm_lint.txt"), "w") as f:
        subprocess.run(["genvm-lint", "check", "contracts/self_report.py"], cwd=ROOT, stdout=f, stderr=subprocess.STDOUT)
    run(py, "-m", "pytest")
    art = os.path.join(ROOT, "artifacts")
    if os.path.isdir(art) and not os.listdir(art):
        os.rmdir(art)
    run(py, "verify.py")
    run(py, "scripts/leak_scan.py")
    run(py, "scripts/manifest.py")


if __name__ == "__main__":
    main()
