"""MANIFEST.json covers every file and every hash matches; verify.py reproduces the headline."""
import os
import subprocess
import sys

import pytest

TOOL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOL)
import make_manifest  # noqa: E402

KIT = os.path.dirname(os.path.dirname(TOOL))


def test_manifest_hashes_match_and_cover_every_file():
    import json
    m = json.load(open(os.path.join(TOOL, "MANIFEST.json")))
    now = {f: make_manifest.sha(os.path.join(TOOL, f)) for f in make_manifest.files()}
    assert set(m["files"]) == set(now), set(m["files"]) ^ set(now)
    bad = [f for f in now if m["files"][f] != now[f]]
    assert not bad, bad


@pytest.mark.skipif(not os.path.isdir(os.path.join(KIT, "research", "prediction-market-resolution", "data", "tx")),
                    reason="kit receipts not present")
def test_verify_reproduces_headline():
    r = subprocess.run([sys.executable, os.path.join(TOOL, "verify.py")], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "VERIFIED: 25 headline numbers" in r.stdout
