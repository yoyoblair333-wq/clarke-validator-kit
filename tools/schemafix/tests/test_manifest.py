"""Every file in MANIFEST.json still has the hash recorded there."""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from sfx import manifest  # noqa: E402


def test_manifest_hashes_match():
    m = json.load(open(os.path.join(ROOT, "MANIFEST.json")))
    for rel, rec in m["files"].items():
        assert manifest.sha(rel) == rec["sha256"], rel
        if rec["producer_sha256"]:
            assert manifest.sha(rec["producer"]) == rec["producer_sha256"], rec["producer"]
        for i, h in rec["inputs"].items():
            assert manifest.sha(i) == h, (rel, i)


def test_prereg_is_listed_and_pins_the_deployed_contracts():
    m = json.load(open(os.path.join(ROOT, "MANIFEST.json")))
    p = json.load(open(os.path.join(ROOT, "data", "prereg.json")))
    for rel, h in p["pinned_sha256"].items():
        assert m["files"][rel]["sha256"] == h
