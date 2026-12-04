"""Evidence lineage, the independent verifier's result, and the leak scan. Offline."""
import csv
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "sbtools"))
import lineage  # noqa: E402

LIVE = (ROOT / "data" / "summary.json").exists()
live = pytest.mark.skipif(not LIVE, reason="live run not evaluated yet")


@live
def test_manifest_hashes_recompute():
    assert lineage.check() == []


@live
def test_manifest_covers_every_data_file():
    man = json.load(open(ROOT / "MANIFEST.json"))
    listed = {e["path"] for e in man["files"]}
    on_disk = {str(p.relative_to(ROOT)) for p in (ROOT / "data").rglob("*") if p.is_file()}
    assert on_disk - {"data/live_run.json.tmp"} <= listed
    assert all(e["produced_by"] for e in man["files"])


@live
def test_independent_verifier_passes_everything():
    rep = json.load(open(ROOT / "data" / "verify_report.json"))
    assert rep["fail"] == 0 and rep["pass"] == rep["checks"] > 50


@live
def test_summary_matches_grades_csv():
    rows = list(csv.DictReader(open(ROOT / "data" / "grades.csv")))
    s = json.load(open(ROOT / "data" / "summary.json"))
    assert len(rows) == s["answers_graded"]
    assert sum(r["gold"] == r["chain"] for r in rows) == s["exact_agreement_with_key"]


@live
def test_evaluate_is_reproducible(tmp_path):
    before = (ROOT / "data" / "summary.json").read_bytes()
    subprocess.run([sys.executable, str(ROOT / "evaluate.py")], check=True, capture_output=True)
    assert (ROOT / "data" / "summary.json").read_bytes() == before


def test_leak_scan_finds_nothing():
    assert lineage.leaks() == []


def test_leak_scan_catches_a_planted_key(tmp_path):
    keys = tmp_path / "keys.json"
    k = "ab" * 32
    keys.write_text(json.dumps({"sealedbench-test": "0x" + k}))
    (tmp_path / "a.txt").write_text("nothing here")
    (tmp_path / "b.txt").write_text("oops 0x" + k)
    (tmp_path / "c.txt").write_text("private_key = " + "cd" * 32)
    assert sorted(lineage.leaks(str(tmp_path), str(keys))) == ["b.txt", "c.txt", "keys.json"]


def test_key_file_is_outside_the_repository():
    assert not str(lineage.KEYS).startswith(str(ROOT.parents[1]))
