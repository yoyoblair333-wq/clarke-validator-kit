"""One command: rebuild every result from data/inputs/ and check it.

    python3 reproduce.py              # offline
    python3 reproduce.py --snapshot   # first re-copy the inputs from git at the pinned kit commit

No transaction is ever sent: the pre-registered live step (C3) did not pass its gate (data/results.json "C3").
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
    run(py, "-m", "anchor.modes")        # refuses to change the pre-registered labels
    run(py, "-m", "anchor.power")        # seeded: byte-identical to the pre-registered file
    run(py, "-m", "anchor.analyze")
    run(py, "scripts/build_summary.py")
    run(py, "verify.py")
    run(py, "scripts/leak_scan.py")
    run(py, "-m", "pytest")
    art = os.path.join(ROOT, "artifacts")          # empty folder a pytest plugin may create
    if os.path.isdir(art) and not os.listdir(art):
        os.rmdir(art)
    run(py, "scripts/manifest.py")


if __name__ == "__main__":
    main()
