"""MANIFEST.json covers every data/patch/contract file and every hash recomputes."""
import hashlib
import json

import make_manifest
from conftest import ROOT


def test_manifest_hashes_recompute():
    m = json.loads((ROOT / "MANIFEST.json").read_text())
    assert m["files"]
    for f in m["files"]:
        assert hashlib.sha256((ROOT / f["path"]).read_bytes()).hexdigest() == f["sha256"], f["path"]
        assert f["producer"] and f["inputs"], f["path"]


def test_manifest_lists_every_file():
    m = json.loads((ROOT / "MANIFEST.json").read_text())
    listed = {f["path"] for f in m["files"]}
    on_disk = {p.relative_to(ROOT).as_posix() for sub in ("data", "patches", "contracts")
               for p in (ROOT / sub).rglob("*") if p.is_file()}
    assert listed == on_disk


def test_manifest_detects_change(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "patches").mkdir()
    (tmp_path / "contracts").mkdir()
    f = tmp_path / "data/results"
    f.mkdir()
    (f / "summary.json").write_text("{}")
    before = make_manifest.build(tmp_path)["files"][0]["sha256"]
    (f / "summary.json").write_text("{ }")
    assert make_manifest.build(tmp_path)["files"][0]["sha256"] != before
