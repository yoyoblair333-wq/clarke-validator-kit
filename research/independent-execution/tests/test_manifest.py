import json
import os

from iex import manifest


def test_manifest_hashes_are_current():
    m = json.load(open(manifest.OUT, encoding="utf-8"))
    assert m["files"], "empty manifest"
    for rel, e in m["files"].items():
        assert manifest.sha(rel) == e["sha256"], rel
        if e["producer_sha256"] is not None:
            assert manifest.sha(e["producer"]) == e["producer_sha256"], rel
        for i, h in e["inputs"].items():
            assert manifest.sha(i) == h, (rel, i)


def test_every_data_file_is_listed():
    m = json.load(open(manifest.OUT, encoding="utf-8"))
    data = []
    for d, _, files in os.walk(os.path.join(manifest.ROOT, "data")):
        for f in files:
            data.append(os.path.relpath(os.path.join(d, f), manifest.ROOT))
    assert sorted(data) == sorted(k for k in m["files"] if k.startswith("data/"))
