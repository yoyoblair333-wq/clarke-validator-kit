"""No key material and no process wording in this folder. Never prints a key."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from sfx import leakscan  # noqa: E402


def test_no_key_material_or_process_wording():
    r = leakscan.scan()
    assert r["result"] == "PASS", {k: v if k == "wording" else len(v) for k, v in r["findings"].items()}


def test_scan_finds_a_planted_key(tmp_path, monkeypatch):
    fake = "ab" * 32
    keys = tmp_path / "keys.json"
    keys.write_text('{"r": "0x%s"}' % fake)
    (tmp_path / "scan").mkdir()
    (tmp_path / "scan" / "x.txt").write_text("hello " + fake)
    monkeypatch.setattr(leakscan, "KEYS", str(keys))
    assert leakscan.scan(str(tmp_path / "scan"))["findings"]["known_key"] == ["x.txt"]


def test_wording_rule_allows_model_ids_only(tmp_path):
    (tmp_path / "a.md").write_text("Leader models: claude-sonnet-5.5, gemini-3.5-flash-lite. UA header: User-Agent.")
    (tmp_path / "b.md").write_text("Written with Claude.")
    r = leakscan.scan(str(tmp_path))
    assert r["findings"]["wording"] == ["b.md: claude"]
