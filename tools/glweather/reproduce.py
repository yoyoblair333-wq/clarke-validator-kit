#!/usr/bin/env python3
"""One command: regenerate every number on the dashboard and in README.md from the pinned inputs.
No transaction is sent and nothing outside this folder is written.

Order: pre-registration hash check, analysis (500 + 500 permutations), the atlas's own verifier run from a
scratch copy (C3 cross-check), dashboard, leak scan, this folder's independent verifier, final dashboard and
leak scan, manifest, tests.

    python3 reproduce.py            (add --refresh to read new studionet receipts first; read-only)
"""
import hashlib
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
PREREG_SHA256 = "7306ba2c80e569b45088ebd873b0cfb292ca3f3baa42027b2e41bd00557bb2a3"


def sh(*args):
    print("+", " ".join(args), flush=True)
    subprocess.run(list(args), cwd=ROOT, check=True)


def main():
    got = hashlib.sha256(open(os.path.join(ROOT, "data", "prereg.json"), "rb").read()).hexdigest()
    assert got == PREREG_SHA256, "data/prereg.json changed after registration"
    if "--refresh" in sys.argv:
        sh(PY, "-m", "glweather", "refresh")
    sh(PY, "-m", "glweather", "analyze")
    sh(PY, "-m", "glweather", "crosscheck")
    sh(PY, "-m", "glweather", "dashboard")
    sh(PY, "-m", "glweather.release", "leakscan")
    sh(PY, "verify.py")
    sh(PY, "-m", "glweather", "dashboard")
    sh(PY, "-m", "glweather.release", "leakscan")
    sh(PY, "-m", "glweather.release", "manifest")
    sh(PY, "-m", "pytest", "-q")
    s = json.load(open(os.path.join(ROOT, "data", "summary.json")))
    print(json.dumps({"C1_pass": s["C1"]["pass"], "C1_detected": "%d/%d" % (s["C1"]["detected"], s["C1"]["cluster_rounds"]),
                      "C1_false_alarm": s["C1"]["false_alarm"]["false_alarm_share"],
                      "C2_within_15min": "%d/%d" % (s["C2"]["within_15min_any_provider"], s["C2"]["detected_clusters"]),
                      "C3_exact": s["C3"]["pass"]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
