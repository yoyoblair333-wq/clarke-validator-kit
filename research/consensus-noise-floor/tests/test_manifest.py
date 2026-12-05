import hashlib
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_manifest_hashes_match():
    m = json.load(open(os.path.join(ROOT, "MANIFEST.json")))
    volatile = {"MANIFEST.json"}
    for rel, e in m["files"].items():
        if rel in volatile:
            continue
        got = hashlib.sha256(open(os.path.join(ROOT, rel), "rb").read()).hexdigest()
        assert got == e["sha256"], rel


def test_raw_sums():
    for line in open(os.path.join(ROOT, "data", "live", "SHA256SUMS")):
        want, name = line.split()
        assert hashlib.sha256(open(os.path.join(ROOT, "data", "live", name), "rb").read()).hexdigest() == want
