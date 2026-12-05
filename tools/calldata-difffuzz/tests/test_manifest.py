import hashlib
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_manifest_hashes():
    m = json.load(open(os.path.join(ROOT, "MANIFEST.json")))
    bad = [p for p, h in m["files"].items()
           if hashlib.sha256(open(os.path.join(ROOT, p), "rb").read()).hexdigest() != h]
    assert not bad, bad
