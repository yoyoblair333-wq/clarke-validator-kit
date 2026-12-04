"""Evidence lineage: every file in MANIFEST.json still has the recorded SHA-256, and so do its
producer and inputs."""
import json
import os

from cgb import manifest

M = os.path.join(manifest.ROOT, "MANIFEST.json")


def test_manifest_covers_every_lineage_file():
    files = json.load(open(M))["files"]
    for rel in manifest.LINEAGE:
        if os.path.exists(os.path.join(manifest.ROOT, rel)):
            assert rel in files, rel


def test_hashes_recompute():
    files = json.load(open(M))["files"]
    for rel, e in files.items():
        assert manifest.sha(rel) == e["sha256"], rel
        assert manifest.sha(e["producer"]) == e["producer_sha256"], e["producer"]
        for i, h in e["inputs"].items():
            assert manifest.sha(i) == h, (rel, i)
