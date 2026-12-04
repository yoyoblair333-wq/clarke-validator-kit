"""Evidence lineage, sources and leaks: recompute every hash; scan for keys."""
import hashlib
import json
import subprocess
import sys

import pytest

from conftest import ROOT


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def test_manifest_hashes_recompute():
    m = json.loads((ROOT / "MANIFEST.json").read_text())
    assert m["files"], "manifest is empty"
    for rel, f in m["files"].items():
        assert sha(ROOT / rel) == f["sha256"], rel
    for rel, h in m["input_sha256"].items():
        assert sha(ROOT / rel) == h, rel


def test_manifest_covers_every_output():
    m = json.loads((ROOT / "MANIFEST.json").read_text())
    on_disk = {str(p.relative_to(ROOT)) for p in (ROOT / "data" / "outputs").rglob("*") if p.is_file()}
    assert on_disk == set(m["files"])


def test_source_excerpts_recompute():
    idx = json.loads((ROOT / "data" / "sources" / "sources.json").read_text())
    assert idx["commit"] == "0e6e8c55d86b4f14234fb6e49a4052074fb93e57"
    for sid, e in {**idx["excerpts"], **idx["web"]}.items():
        assert sha(ROOT / "data" / "sources" / f"{sid}.txt") == e["excerpt_sha256"], sid
        if "url" in e and sid in idx["excerpts"]:
            assert idx["commit"] in e["url"]


def test_protocol_facts_used_are_in_the_excerpts():
    src = lambda n: (ROOT / "data" / "sources" / f"{n}.txt").read_text()
    h = src("x402-http-v2-headers")
    for name in ("PAYMENT-REQUIRED", "PAYMENT-SIGNATURE", "PAYMENT-RESPONSE", "402 Payment Required"):
        assert name in h
    assert "X-PAYMENT" in src("x402-http-v1-x-payment")
    assert "transferWithAuthorization" in src("x402-exact-evm-eip3009")
    assert "arbitration" in src("x402-auth-capture-evm-operators")
    assert "refund" in src("x402-auth-capture")
    assert "issuedAt" in src("x402-offer-receipt-fields")


def test_leak_scan_clean():
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "leak_scan.py")], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout


def test_leak_scan_detects_a_planted_key(tmp_path, monkeypatch):
    sys.path.insert(0, str(ROOT / "tools"))
    import leak_scan
    from app.evm import dev_account
    (tmp_path / "x.txt").write_text("oops " + dev_account(3).key.hex())
    hits, _ = leak_scan.scan(tmp_path)
    assert hits and hits[0][1] == "anvil dev key #3"
