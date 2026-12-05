"""One command: rebuild the contracts, the pinned source list, the analysis, the archive and the report from the
saved studionet records, then lint, test, verify, leak-scan and hash.

    python3 reproduce.py           offline (about a minute)
    python3 reproduce.py --live    first re-run the studionet experiment (needs genlayer-py >= 0.19 at
                                   $GMS_LIVE_PY, default /tmp/glv/bin/python; resumable, <= 89 transactions)
"""
import glob
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))


def run(*cmd, **kw):
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=ROOT, check=True, **kw)


def main():
    py = sys.executable
    run(py, "build.py")
    if "--live" in sys.argv:
        live = os.environ.get("GMS_LIVE_PY", "/tmp/glv/bin/python")
        run(live, "-m", "gms.live", "probe")
        run(live, "-m", "gms.live", "probe2")
        run(py, "-m", "gms.sources")
        run(live, "-m", "gms.live", "deploy")
        run(live, "-m", "gms.live", "run")
        run(live, "-m", "gms.live", "refresh")
    run(py, "-m", "gms.sources")      # must reproduce data/sources.json byte for byte (a test checks the pinned sha256)
    run(py, "-m", "gms.analysis")
    run(py, "scripts/chart.py")
    run(py, "scripts/live_evidence.py")
    with open(os.path.join(ROOT, "data", "genvm_lint.txt"), "w") as f:
        for c in sorted(glob.glob(os.path.join(ROOT, "contracts", "*.py"))):
            f.write("$ genvm-lint check contracts/%s\n" % os.path.basename(c))
            f.flush()
            subprocess.run(["genvm-lint", "check", c], cwd=ROOT, stdout=f, stderr=subprocess.STDOUT, check=True)
    run(py, "-m", "pytest")
    shutil.rmtree(os.path.join(ROOT, "artifacts"), ignore_errors=True)
    run(py, "verify.py")
    run(py, "scripts/leak_scan.py")
    run(py, "scripts/manifest.py")


if __name__ == "__main__":
    main()
