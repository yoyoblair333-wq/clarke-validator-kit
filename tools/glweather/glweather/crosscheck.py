"""Cross-check C3 with the receipts atlas's own independent verifier (research/receipts-atlas/verify.py), which
re-reads the raw receipts from the kit's git objects at the atlas's pinned commit with its own parser.

The verifier writes its report next to itself, so it is run from a scratch copy: the atlas folder is only read.
Output: data/atlas_verify_crosscheck.json (the router and claude-sonnet rows, plus the overall PASS count).

    python -m glweather crosscheck
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

from .ingest import DATA, KIT

ATLAS_DIR = os.path.join(KIT, "research", "receipts-atlas")
OUT = os.path.join(DATA, "atlas_verify_crosscheck.json")


def run():
    tmp = tempfile.mkdtemp(prefix="glweather-verify-")
    try:
        scratch = os.path.join(tmp, "receipts-atlas")
        shutil.copytree(ATLAS_DIR, scratch, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
        src = open(os.path.join(scratch, "verify.py")).read()
        # same code; only where it finds the kit (the real one, read-only) changes
        src = src.replace('KIT = os.path.abspath(os.path.join(HERE, "..", ".."))', "KIT = %r" % KIT, 1)
        assert "KIT = %r" % KIT in src, "verify.py layout changed"
        open(os.path.join(scratch, "verify.py"), "w").write(src)
        p = subprocess.run([sys.executable, "verify.py"], cwd=scratch, capture_output=True, text=True, timeout=3000)
        rep = json.load(open(os.path.join(scratch, "data", "verify_report.json")))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    checks = rep["checks"]
    keep = [c for c in checks if any(k in c["check"].lower() for k in ("router", "claude-sonnet", "claude_sonnet", "timeout clustering"))]
    out = {"verifier": "research/receipts-atlas/verify.py (run from a scratch copy)", "exit_code": p.returncode,
           "checks_total": len(checks), "checks_pass": sum(1 for c in checks if c["result"] == "PASS"),
           "relevant": keep, "relevant_all_pass": bool(keep) and all(c["result"] == "PASS" for c in keep)}
    json.dump(out, open(OUT, "w"), indent=1, sort_keys=True, default=str)
    return out


if __name__ == "__main__":
    r = run()
    print(json.dumps({k: r[k] for k in ("exit_code", "checks_total", "checks_pass", "relevant_all_pass")}))
