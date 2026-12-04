"""Every file is in MANIFEST.json with the hash it has now, and nothing is missing from it."""
import hashlib
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = {"__pycache__", ".pytest_cache", "artifacts"}


def test_manifest_hashes_and_coverage():
    m = json.load(open(os.path.join(ROOT, "MANIFEST.json"), encoding="utf-8"))
    listed = {e["path"]: e["sha256"] for e in m["files"]}
    bad = [p for p, h in listed.items()
           if not os.path.exists(os.path.join(ROOT, p)) or hashlib.sha256(open(os.path.join(ROOT, p), "rb").read()).hexdigest() != h]
    assert not bad, bad[:5]
    present = []
    for dp, dn, fn in os.walk(ROOT):
        dn[:] = [d for d in dn if d not in SKIP_DIRS]
        for f in fn:
            rel = os.path.relpath(os.path.join(dp, f), ROOT)
            if rel != "MANIFEST.json" and not f.endswith((".pyc", ".tmp")):
                present.append(rel)
    missing = sorted(set(present) - set(listed))
    assert not missing, missing[:5]
