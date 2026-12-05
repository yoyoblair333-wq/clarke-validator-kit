"""Integrity of the committed evidence: hashes, pre-registration order, manifest, leak scan, public-file rule."""
import hashlib
import json
import os
import re

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def sha(p):
    return hashlib.sha256(open(os.path.join(ROOT, p), "rb").read()).hexdigest()


def test_prereg_hash_and_item_set_hash():
    p = json.load(open(os.path.join(ROOT, "data", "prereg.json")))
    body = json.dumps(p["registration"], sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    assert hashlib.sha256(body.encode()).hexdigest() == p["sha256"]
    assert sha("data/inputs/blindspot_v1.json") == p["registration"]["item_set_sha256"]
    src = json.load(open(os.path.join(ROOT, "data", "inputs", "SOURCES.json")))
    assert src["blindspot_v1.json"]["sha256"] == src["blindspot_v1.json"]["sha256_expected"]


def test_frozen_original_untouched_if_present():
    orig = os.path.join(ROOT, "..", "burden-flip", "data", "blindspot_v1.json")
    if not os.path.exists(orig):
        pytest.skip("sibling folder not present")
    want = open(os.path.join(ROOT, "..", "burden-flip", "data", "blindspot_v1.sha256")).read().split()[0]
    assert hashlib.sha256(open(orig, "rb").read()).hexdigest() == want == sha("data/inputs/blindspot_v1.json")


def test_prereg_before_first_transaction():
    p = json.load(open(os.path.join(ROOT, "data", "prereg.json")))
    run = json.load(open(os.path.join(ROOT, "data", "live", "run.json")))
    sends = [r["sent_at"] for b in ("smoke", "txs", "swap") for r in run[b].values() if r.get("sent_at")]
    assert run["prereg_sha256"] == p["sha256"]
    assert p["registered_at"] <= min(sends)
    assert run["sent"] <= 72


def test_raw_sums():
    for line in open(os.path.join(ROOT, "data", "live", "SHA256SUMS")):
        want, name = line.split()
        assert sha(os.path.join("data", "live", name)) == want


def test_manifest_recomputes():
    m = json.load(open(os.path.join(ROOT, "MANIFEST.json")))
    skip = {"data/leak_scan.json", "data/verify_report.json"}   # rewritten by reproduce.py after the manifest
    for rel, h in m["files"].items():
        if rel.startswith("tests/") or rel in skip:
            continue
        assert sha(rel) == h, rel


def test_leak_scan_clean():
    r = json.load(open(os.path.join(ROOT, "data", "leak_scan.json")))
    assert r["files_with_key_material"] == 0 and r["files_with_generic_secret_assignment"] == 0


PUBLIC = ["README.md", "data/prior_art.md"]
WORDS = re.compile(r"(?i)\b(ai[- ]assistant|coding assistant|language[- ]model assistant|"
                   r"(?:generated|written|produced) (?:by|with) (?:an? )?(?:ai|llm|chatbot))\b")


def test_public_files_do_not_describe_how_the_work_was_produced():
    for p in PUBLIC:
        t = open(os.path.join(ROOT, p), encoding="utf-8").read()
        assert not WORDS.search(t), p
