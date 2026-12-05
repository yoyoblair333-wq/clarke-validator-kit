"""Study integrity: blind inputs, checklist commit, pre-registration pins, manifest, leak scan."""
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from gg import checklists as CK  # noqa: E402
from gg import leakscan, manifest  # noqa: E402
import glground as G  # noqa: E402


def sha(p):
    return hashlib.sha256(open(os.path.join(ROOT, p), "rb").read()).hexdigest()


def test_blind_file_has_no_labels():
    b = json.load(open(os.path.join(ROOT, "data", "blind_questions.json")))
    assert len(b) == 51 and all(set(r) == {"id", "type", "question"} for r in b)


def test_checklists_committed_and_valid():
    c = json.load(open(os.path.join(ROOT, "data", "checklists.commit.json")))
    assert sha("data/checklists.json") == c["sha256"]
    d = CK.load()
    assert len(d["by_question"]) == 28 and len(d["items"]) == 51
    assert all(G.gg_checklist_check(v["checklist"]) == [] for v in d["by_question"].values())
    assert CK.build() == d          # the module still produces exactly the committed file


def test_prereg_pins_hold():
    pre = json.load(open(os.path.join(ROOT, "data", "prereg.json")))
    assert {p: sha(p) for p in pre["pinned_sha256"]} == pre["pinned_sha256"]
    assert pre["budget"]["planned"] <= pre["budget"]["max_tx"] == 70


def test_manifest_hashes():
    m = json.load(open(os.path.join(ROOT, "MANIFEST.json")))
    for rel, v in m["files"].items():
        if rel in ("README.md",):
            continue
        assert sha(rel) == v["sha256"], rel


def test_leak_scan_clean():
    assert leakscan.scan()["result"] == "PASS"
