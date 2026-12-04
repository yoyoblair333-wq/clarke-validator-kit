#!/usr/bin/env python3
"""One command: regenerate every number in README.md from the specs and the raw data. No transaction
is sent. Order: hash the raw data, recompile, rebuild the bundle (must be byte-identical to the one
deployed), recompute the tables, compare with the saved chain re-read, verify independently, scan
for leaks, rewrite the manifest, run every test.

    python3 reproduce.py          (add --reread to re-read every hash from studionet first; read-only)
"""
import hashlib
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
RAW = os.path.join(ROOT, "data", "live")
BUNDLE = ["specs/price_oracle.yaml", "specs/yes_no.yaml", "specs/invoice_extraction.yaml", "specs/ticket_labels.yaml",
          "specs/vendor_ranking.yaml", "specs/news_summary.yaml"]


def sh(*args):
    print("+", " ".join(args), flush=True)
    subprocess.run(list(args), cwd=ROOT, check=True)


def sums():
    lines = []
    for f in sorted(os.listdir(RAW)):
        if f == "SHA256SUMS":
            continue
        lines.append("%s  %s" % (hashlib.sha256(open(os.path.join(RAW, f), "rb").read()).hexdigest(), f))
    open(os.path.join(RAW, "SHA256SUMS"), "w").write("\n".join(lines) + "\n")
    print("data/live/SHA256SUMS: %d raw files" % len(lines))


def main():
    sums()
    sh(PY, "-m", "eqsynth", "compile-all", "specs", "-o", "compiled")
    sh(PY, "-m", "eqsynth", "bundle", *BUNDLE, "-o", "contracts/eqsynth_probe.py")
    sh(PY, "-m", "eqsynth.analyze")
    sh(PY, "crosscheck_chain.py", *([] if "--reread" in sys.argv else ["--offline"]))
    sh(PY, "-m", "eqsynth.leakscan")
    sh(PY, "verify.py")
    sh(PY, "-m", "eqsynth.manifest")
    sh(PY, "-m", "pytest")
    return 0


if __name__ == "__main__":
    sys.exit(main())
